"""Embedding wrapper for local sentence-transformers (or future API backends)."""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Sequence

from src.config import load_config

logger = logging.getLogger(__name__)


class Embedder:
    """Thin wrapper around a sentence-transformers model."""

    def __init__(self, model_name: str | None = None) -> None:
        config = load_config()
        self.model_name = model_name or config["env"]["embedding_model"]
        self._model = None

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            logger.info("Loading embedding model: %s", self.model_name)
            self._model = SentenceTransformer(self.model_name)
        return self._model

    @property
    def dimension(self) -> int:
        model = self._load()
        return int(model.get_sentence_embedding_dimension())

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        vectors = model.encode(
            list(texts),
            normalize_embeddings=True,
            show_progress_bar=len(texts) > 20,
        )
        return [vector.tolist() for vector in vectors]

    def embed_query(self, text: str) -> list[float]:
        vectors = self.embed_documents([text])
        return vectors[0]


@lru_cache(maxsize=1)
def get_embedder(model_name: str | None = None) -> Embedder:
    """Cached embedder singleton for app/index rebuild processes."""
    return Embedder(model_name=model_name)


def clear_embedder_cache() -> None:
    get_embedder.cache_clear()
