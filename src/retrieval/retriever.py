"""Lexical retrieval over the chunk index with scheme/attr filtering and deterministic boosts."""

from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.config import load_config
from src.retrieval.attr_hints import hint_attr
from src.retrieval.scheme_resolver import resolve_scheme_id

logger = logging.getLogger(__name__)

CHUNKS_META_FILE = "chunks_meta.json"
SCHEME_BOOST = 0.05
ATTR_BOOST = 0.08
OVERVIEW_BOOST = 0.02
CORPUS_SHARED = "corpus-shared"

_URL_RE = re.compile(r"https?://\S+")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {
        "a", "about", "an", "and", "are", "as", "at", "be", "by", "can", "could",
        "do", "does", "for", "from", "give", "has", "have", "how", "i", "in", "is",
        "it", "its", "know", "me", "my", "of", "on", "or", "please", "tell", "that",
        "the", "this", "to", "want", "was", "what", "whats", "which", "with",
        "would", "you", "your",
    }
)


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens with stopwords removed and a light suffix strip."""
    tokens: list[str] = []
    for tok in _TOKEN_RE.findall(_URL_RE.sub(" ", text or "").lower()):
        if tok in _STOPWORDS:
            continue
        if len(tok) > 5 and tok.endswith("ing"):
            tok = tok[:-3]
        elif len(tok) > 5 and tok.endswith("ed"):
            tok = tok[:-2]
        elif len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
            tok = tok[:-1]
        tokens.append(tok)
    return tokens


def load_chunks_meta(index_dir: str | Path) -> dict[str, Any]:
    """Load ``chunks_meta.json`` (aligned ``ids`` / ``documents`` / ``metadatas``)."""
    path = Path(index_dir) / CHUNKS_META_FILE
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing {path}. Run scripts/rebuild_index.py first."
        )
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class ScoredChunk:
    """One retrieved chunk with raw relevance and post-boost scores."""

    id: str
    text: str
    metadata: dict[str, Any]
    score: float
    raw_score: float


class Retriever:
    """
    Keyword retrieval over the committed chunk index.

    ``raw_score`` is the IDF-weighted share of the question's terms found in a
    chunk (0–1), so ``retrieval.min_score`` keeps its meaning as a relevance floor.
    """

    def __init__(
        self,
        config: dict[str, Any] | None = None,
        *,
        meta: dict[str, Any] | None = None,
    ) -> None:
        self.config = config or load_config()
        self.meta = meta or load_chunks_meta(self.config["paths"]["index_dir"])
        ids = self.meta["ids"]
        if not (len(ids) == len(self.meta["documents"]) == len(self.meta["metadatas"])):
            raise ValueError("chunks_meta ids/documents/metadatas are misaligned")

        self._doc_terms = [set(tokenize(doc)) for doc in self.meta["documents"]]
        doc_freq: Counter[str] = Counter()
        for terms in self._doc_terms:
            doc_freq.update(terms)
        n_docs = len(self._doc_terms)
        self._idf = {
            term: math.log((n_docs + 1) / (df + 1)) + 1.0 for term, df in doc_freq.items()
        }
        self._unseen_idf = math.log(n_docs + 1) + 1.0

    @property
    def top_k(self) -> int:
        return int(self.config["retrieval"]["top_k"])

    @property
    def min_score(self) -> float:
        return float(self.config["retrieval"]["min_score"])

    def retrieve(
        self,
        question: str,
        *,
        context_scheme_id: str | None = None,
    ) -> list[ScoredChunk]:
        """
        Retrieve top chunks for ``question``.

        ``context_scheme_id`` (e.g. the scheme a chat thread was last about) is
        used only when the question itself names no scheme.

        Empty list means insufficient evidence (caller should not invent facts).
        """
        scheme_id = resolve_scheme_id(question, self.config) or context_scheme_id
        attr = hint_attr(question)
        logger.debug("Resolved scheme_id=%s attr=%s", scheme_id, attr)

        query_terms = set(tokenize(question))
        if not query_terms:
            return []
        weights = {t: self._idf.get(t, self._unseen_idf) for t in query_terms}
        total_weight = sum(weights.values())

        candidates: list[ScoredChunk] = []
        for row, doc_terms in enumerate(self._doc_terms):
            meta = self.meta["metadatas"][row]
            if not self._passes_hard_filters(meta, scheme_id=scheme_id, attr=attr):
                continue

            raw = sum(w for t, w in weights.items() if t in doc_terms) / total_weight

            boost = 0.0
            if scheme_id and meta.get("scheme_id") == scheme_id:
                boost += SCHEME_BOOST
            if attr and meta.get("attr") == attr:
                boost += ATTR_BOOST
            if not attr and meta.get("attr") == "overview":
                boost += OVERVIEW_BOOST

            candidates.append(
                ScoredChunk(
                    id=self.meta["ids"][row],
                    text=self.meta["documents"][row],
                    metadata=meta,
                    score=raw + boost,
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
