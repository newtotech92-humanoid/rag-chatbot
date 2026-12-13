"""Build the canonical ≤3-sentence answer envelope with one citation."""

from __future__ import annotations

import re
from typing import Any, Sequence

from src.generation.prompts import (
    DISCLAIMER,
    render_insufficient_context,
    render_performance_redirect,
    render_pii_refusal,
    render_refusal,
)
from src.retrieval.retriever import ScoredChunk

_URL_RE = re.compile(r"https?://\S+", re.I)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def split_sentences(text: str) -> list[str]:
    parts = _SENTENCE_SPLIT.split((text or "").strip())
    return [p.strip() for p in parts if p.strip()]


def cap_sentences(text: str, max_sentences: int = 3) -> str:
    sentences = split_sentences(text)
    if not sentences:
        return ""
    return " ".join(sentences[:max_sentences])


def strip_urls(text: str) -> str:
    cleaned = _URL_RE.sub("", text)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def format_answer(
    raw_text: str,
    chunks: Sequence[ScoredChunk],
    *,
    disclaimer: str = DISCLAIMER,
    max_sentences: int = 3,
    scheme_id: str | None = None,
) -> dict[str, Any]:
    """
    Attach citation + footer fields from the best retrieved chunk.

    ``chunks`` must be non-empty for type=answer.
    """
    if not chunks:
        raise ValueError("format_answer requires at least one chunk")

    best = chunks[0]
    meta = best.metadata
    citation = str(meta.get("source_url") or "").strip()
    last_updated = str(meta.get("last_updated_from_sources") or "").strip()
    resolved_scheme = scheme_id or meta.get("scheme_id")
    if resolved_scheme == "corpus-shared":
        resolved_scheme = None

    text = cap_sentences(strip_urls(raw_text), max_sentences=max_sentences)
    if not text:
        text = cap_sentences(strip_urls(best.text), max_sentences=max_sentences)

    return {
        "type": "answer",
        "text": text,
        "citation_url": citation,
        "last_updated_from_sources": last_updated,
        "disclaimer": disclaimer,
        "scheme_id": resolved_scheme,
    }


def format_insufficient(
    *,
    source_url: str,
    disclaimer: str = DISCLAIMER,
    scheme_id: str | None = None,
    last_updated: str = "",
) -> dict[str, Any]:
    """Facts-not-found envelope — no LLM invention."""
    return {
        "type": "answer",
        "text": strip_urls(render_insufficient_context(source_url)),
        "citation_url": source_url,
        "last_updated_from_sources": last_updated,
        "disclaimer": disclaimer,
        "scheme_id": scheme_id,
    }


def format_refusal(
    *,
    educational_url: str,
    disclaimer: str = DISCLAIMER,
    scheme_id: str | None = None,
    last_updated: str = "",
) -> dict[str, Any]:
    """Advisory / comparison / out-of-scope refusal envelope."""
    return {
        "type": "refusal",
        "text": strip_urls(render_refusal(educational_url)),
        "citation_url": educational_url,
        "last_updated_from_sources": last_updated,
        "disclaimer": disclaimer,
        "scheme_id": scheme_id,
    }


def format_pii_refusal(
    *,
    educational_url: str = "",
    disclaimer: str = DISCLAIMER,
) -> dict[str, Any]:
    """Hard refuse PII-shaped input; citation is educational link only."""
    citation = educational_url or "https://www.amfiindia.com/investor-corner"
    return {
        "type": "refusal",
        "text": strip_urls(render_pii_refusal()),
        "citation_url": citation,
        "last_updated_from_sources": "",
        "disclaimer": disclaimer,
        "scheme_id": None,
    }


def format_performance_redirect(
    *,
    factsheet_url: str,
    disclaimer: str = DISCLAIMER,
    scheme_id: str | None = None,
    last_updated: str = "",
) -> dict[str, Any]:
    """No return math — point to official factsheet / source page."""
    return {
        "type": "refusal",
        "text": strip_urls(render_performance_redirect(factsheet_url)),
        "citation_url": factsheet_url,
        "last_updated_from_sources": last_updated,
        "disclaimer": disclaimer,
        "scheme_id": scheme_id,
    }


def render_cli(response: dict[str, Any]) -> str:
    """Human-readable CLI card matching architecture §7.6."""
    lines = [
        response.get("text", "").strip(),
        "",
        f"Source: {response.get('citation_url', '')}",
        f"Last updated from sources: {response.get('last_updated_from_sources', '')}",
        "",
        response.get("disclaimer", DISCLAIMER),
    ]
    return "\n".join(lines).strip() + "\n"
