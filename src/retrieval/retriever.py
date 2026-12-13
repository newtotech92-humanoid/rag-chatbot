"""FAISS retrieval with scheme/attr filtering and deterministic boosts."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import faiss
import numpy as np

from src.config import load_config
from src.ingestion.build_index import load_index
from src.retrieval.attr_hints import hint_attr
from src.retrieval.embedder import Embedder, get_embedder
from src.retrieval.scheme_resolver import resolve_scheme_id

logger = logging.getLogger(__name__)

SCHEME_BOOST = 0.05
ATTR_BOOST = 0.08
CORPUS_SHARED = "corpus-shared"


@dataclass(frozen=True)
class ScoredChunk:
    """One retrieved chunk with raw cosine and post-boost scores."""

    id: str
    text: str
    metadata: dict[str, Any]
    score: float
    raw_score: float


class Retriever:
    """Dense retrieval over the Phase 1 FAISS index."""

    def __init__(
        self,
        config: dict[str, Any] | None = None,
        *,
        embedder: Embedder | None = None,
        index: Any | None = None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        self.config = config or load_config()
        self.embedder = embedder or get_embedder(self.config["env"]["embedding_model"])
        if index is None or meta is None:
            index, meta = load_index(self.config["paths"]["index_dir"])
        self.index = index
        self.meta = meta
        if self.index.ntotal != len(self.meta["ids"]):
            raise ValueError(
                f"Index/meta mismatch: ntotal={self.index.ntotal} "
                f"ids={len(self.meta['ids'])}"
            )

    @property
    def top_k(self) -> int:
        return int(self.config["retrieval"]["top_k"])

    @property
    def min_score(self) -> float:
        return float(self.config["retrieval"]["min_score"])

    def retrieve(self, question: str) -> list[ScoredChunk]:
        """
        Retrieve top chunks for ``question``.

        Empty list means insufficient evidence (caller should not invent facts).
        """
        scheme_id = resolve_scheme_id(question, self.config)
        attr = hint_attr(question)
        logger.debug("Resolved scheme_id=%s attr=%s", scheme_id, attr)

        query_vec = self.embedder.embed_query(question)
        k_search = min(self.index.ntotal, max(32, self.top_k * 8))
        q = np.asarray([query_vec], dtype=np.float32)
        faiss.normalize_L2(q)
        scores, rows = self.index.search(q, k_search)

        candidates: list[ScoredChunk] = []
        for raw_score, row in zip(scores[0], rows[0], strict=True):
            if row < 0:
                continue
            meta = self.meta["metadatas"][row]
            chunk_id = self.meta["ids"][row]
            text = self.meta["documents"][row]
            raw = float(raw_score)

            if not self._passes_hard_filters(meta, scheme_id=scheme_id, attr=attr):
                continue

            boost = 0.0
            if scheme_id and meta.get("scheme_id") == scheme_id:
                boost += SCHEME_BOOST
            if attr and meta.get("attr") == attr:
                boost += ATTR_BOOST

            final = raw + boost
            candidates.append(
                ScoredChunk(
                    id=chunk_id,
                    text=text,
                    metadata=meta,
                    score=final,
                    raw_score=raw,
                )
            )

        # Prefer exact attr match when available in the filtered pool
        if attr:
            exact = [c for c in candidates if c.metadata.get("attr") == attr]
            if exact:
                candidates = exact
            elif scheme_id:
                overview = [
                    c
                    for c in candidates
                    if c.metadata.get("attr") == "overview"
                    and c.metadata.get("scheme_id") == scheme_id
                ]
                if overview:
                    candidates = overview

        candidates.sort(key=lambda c: (-c.score, c.id))
        hits = [c for c in candidates if c.raw_score >= self.min_score][: self.top_k]

        logger.debug(
            "Hits: %s",
            [(h.id, round(h.raw_score, 4), round(h.score, 4)) for h in hits],
        )
        return hits

    @staticmethod
    def _passes_hard_filters(
        meta: dict[str, Any],
        *,
        scheme_id: str | None,
        attr: str | None,
    ) -> bool:
        meta_scheme = meta.get("scheme_id")
        meta_attr = meta.get("attr")

        if attr == "process":
            # Process questions: allow shared process chunk only for citation pool
            return meta_scheme == CORPUS_SHARED and meta_attr == "process"

        if meta_scheme == CORPUS_SHARED:
            # Never cite shared process for scheme fee/NAV-style facts
            return False

        if scheme_id and meta_scheme != scheme_id:
            return False

        return True


@lru_cache(maxsize=1)
def get_retriever() -> Retriever:
    return Retriever()


def clear_retriever_cache() -> None:
    get_retriever.cache_clear()
