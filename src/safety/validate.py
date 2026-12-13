"""Formatter-adjacent validation for grounded answers."""

from __future__ import annotations

import re
from typing import Any, Sequence

from src.generation.formatter import (
    cap_sentences,
    format_insufficient,
    format_refusal,
    split_sentences,
    strip_urls,
)
from src.generation.prompts import DISCLAIMER
from src.retrieval.retriever import ScoredChunk

_NUMBER_RE = re.compile(
    r"(?<![A-Za-z])(?:₹\s*)?\d+(?:,\d{3})*(?:\.\d+)?%?(?![A-Za-z])"
)

# Post-LLM advice scan — converts answer → refusal (Phase 3 safety net)
ADVICE_KEYWORDS = (
    "should invest",
    "should buy",
    "you should",
    "i recommend",
    "we recommend",
    "recommended for you",
    "recommended",
    "best fund",
    "better than",
    "worse than",
    "must buy",
    "guaranteed returns",
    "will give you",
    "ideal for you",
    "suitable for you",
    "go for this fund",
    "pick this fund",
)


def contains_advice(text: str) -> bool:
    lowered = (text or "").lower()
    return any(phrase in lowered for phrase in ADVICE_KEYWORDS)


def numbers_in_text(text: str) -> set[str]:
    return {m.group(0).replace(" ", "") for m in _NUMBER_RE.finditer(text or "")}


def numbers_grounded(answer: str, context: str) -> bool:
    """True if every number-like token in answer appears in context."""
    answer_nums = numbers_in_text(answer)
    if not answer_nums:
        return True
    context_nums = numbers_in_text(context)
    ctx = context or ""
    for num in answer_nums:
        if num in context_nums:
            continue
        if num in ctx.replace(" ", ""):
            continue
        digits = re.sub(r"[^\d.]", "", num)
        if digits and digits in re.sub(r"[^\d.]", "", ctx):
            continue
        return False
    return True


def validate_response(
    response: dict[str, Any],
    chunks: Sequence[ScoredChunk],
    *,
    max_sentences: int = 3,
    educational_url: str = "",
    disclaimer: str = DISCLAIMER,
) -> dict[str, Any]:
    """
    Enforce sentence cap, citation, advice blocklist, and grounded numbers.

    May convert the envelope to a refusal or insufficient-evidence fallback.
    Skips advice/number checks for pre-built refusal envelopes.
    """
    out = dict(response)
    if out.get("type") == "refusal":
        # Still strip accidental URLs from body; keep envelope citation
        out["text"] = strip_urls(out.get("text", ""))
        out["disclaimer"] = disclaimer
        return out

    text = strip_urls(out.get("text", ""))
    edu = educational_url or "https://www.amfiindia.com/investor-corner"

    if contains_advice(text):
        return format_refusal(
            educational_url=edu,
            disclaimer=disclaimer,
            scheme_id=out.get("scheme_id"),
            last_updated=str(out.get("last_updated_from_sources") or ""),
        )

    text = cap_sentences(text, max_sentences=max_sentences)

    citation = (out.get("citation_url") or "").strip()
    if not citation and chunks:
        citation = str(chunks[0].metadata.get("source_url") or "").strip()
    out["citation_url"] = citation

    text = strip_urls(text)

    context = "\n".join(c.text for c in chunks)
    if chunks and not numbers_grounded(text, context):
        source = citation or str(chunks[0].metadata.get("source_url") or "")
        return format_insufficient(
            source_url=source,
            disclaimer=disclaimer,
            scheme_id=out.get("scheme_id"),
            last_updated=str(
                out.get("last_updated_from_sources")
                or chunks[0].metadata.get("last_updated_from_sources")
                or ""
            ),
        )

    if len(split_sentences(text)) > max_sentences:
        text = cap_sentences(text, max_sentences=max_sentences)

    out["text"] = text
    out["disclaimer"] = disclaimer
    if not out.get("citation_url"):
        out["citation_url"] = citation
    return out
