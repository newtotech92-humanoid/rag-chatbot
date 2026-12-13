"""Embedding and vector retrieval."""

from src.retrieval.attr_hints import hint_attr
from src.retrieval.embedder import Embedder, get_embedder
from src.retrieval.retriever import Retriever, ScoredChunk, get_retriever
from src.retrieval.scheme_resolver import resolve_scheme_id

__all__ = [
    "Embedder",
    "Retriever",
    "ScoredChunk",
    "get_embedder",
    "get_retriever",
    "hint_attr",
    "resolve_scheme_id",
]
