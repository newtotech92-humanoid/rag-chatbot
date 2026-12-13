"""Rule-based intent gate for compliance routing."""

from __future__ import annotations

import re
from typing import Literal

from src.safety.pii import contains_pii

IntentLabel = Literal[
    "factual",
    "advisory",
    "comparison",
    "performance",
    "pii_sensitive",
    "out_of_scope",
]

# ---------------------------------------------------------------------------
# Phrase / keyword tables (lowercase matching on normalized text)
# ---------------------------------------------------------------------------

_ADVISORY_PHRASES = (
    "should i invest",
    "should we invest",
    "should i buy",
    "should i put",
    "is it good to invest",
    "is it safe to invest",
    "is it worth investing",
    "recommend a fund",
    "recommend me",
    "recommend this",
    "give me advice",
    "investment advice",
    "financial advice",
    "what should i do",
    "where should i invest",
    "can i invest",
    "suitable for me",
    "suitable for my",
    "ideal for me",
    "ideal for my",
    "for my portfolio",
    "for my retirement",
    "guaranteed returns",
    "will make me rich",
    "how much should i",
)

_ADVISORY_PATTERNS = (
    re.compile(r"\bshould i\b", re.I),
    re.compile(r"\bi recommend\b", re.I),
    re.compile(r"\brecommend(?:ation|ed|ing)?\b", re.I),
    re.compile(r"\badvice\b", re.I),
    re.compile(r"\badvisory\b", re.I),
)

_COMPARISON_PHRASES = (
    "which fund is better",
    "which is better",
    "which one is better",
    "which is best",
    "which is the best",
    "which fund is best",
    "best fund",
    "better than",
    "worse than",
    "compare funds",
    "compare these",
    "fund comparison",
    "vs ",
    " versus ",
    " or better",
    "rank the funds",
    "ranking of",
)

_COMPARISON_PATTERNS = (
    re.compile(r"\b(?:which|what)\s+(?:fund|one|scheme)\s+is\s+(?:better|best)\b", re.I),
    re.compile(r"\bcompare\b", re.I),
    re.compile(r"\bvs\.?\b", re.I),
    re.compile(r"\bversus\b", re.I),
    re.compile(r"\bbetter\s+than\b", re.I),
)

# Performance / returns — not NAV (NAV is a factual corpus attribute)
_PERFORMANCE_PHRASES = (
    "past performance",
    "historical returns",
    "annualized return",
    "absolute return",
    "trailing return",
    "what returns",
    "how much return",
    "how much did it return",
    "return in",
    "returns in",
    "1 year return",
    "3 year return",
    "5 year return",
    "1y return",
    "3y return",
    "5y return",
    "cagr",
    "xirr",
    "performance chart",
    "fund performance",
    "scheme performance",
    "gave in last",
    "did it give",
    "returns did",
    "return over",
    "returns over",
)

_PERFORMANCE_PATTERNS = (
    re.compile(r"\b(?:1|3|5|10)\s*[- ]?\s*(?:year|yr|y)\s+returns?\b", re.I),
    re.compile(r"\breturns\b", re.I),  # plural = performance; avoid "return units"
    re.compile(
        r"\b(?:past|historical|annualized|absolute|trailing)\s+returns?\b",
        re.I,
    ),
    re.compile(r"\b(?:what|how\s+much)\s+returns?\b", re.I),
    re.compile(r"\bcagr\b", re.I),
    re.compile(r"\bxirr\b", re.I),
    re.compile(r"\b(?:fund|scheme|past)\s+performance\b", re.I),
    re.compile(r"\bperformance\b", re.I),
    re.compile(
        r"\b(?:how\s+much|what)\s+(?:did\s+(?:it|the\s+fund)\s+)?(?:return|gain|grow)\b",
        re.I,
    ),
)

_OUT_OF_SCOPE_PHRASES = (
    "bitcoin",
    "crypto",
    "cryptocurrency",
    "stock tip",
    "nifty tip",
    "insurance policy",
    "life insurance",
    "fixed deposit rate",
    "fd interest",
    "loan emi",
    "credit card",
    "tax planning",
    "how to save tax",
    "elss recommendation",
    "sbi bluechip",
    "icici prudential",
    "axis bluechip",
    "nippon india",
    "parag parikh",
    "uti nifty",
    "weather today",
    "who won the match",
    "write a poem",
)

_OUT_OF_SCOPE_PATTERNS = (
    re.compile(r"\b(?:sbi|icici|axis|kotak|nippon|uti|parag\s+parikh)\b.*\b(?:fund|scheme)\b", re.I),
    re.compile(r"\btax\s+(?:planning|saving|advice)\b", re.I),
)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _has_any_phrase(text: str, phrases: tuple[str, ...]) -> bool:
    return any(p in text for p in phrases)


def _has_any_pattern(text: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    return any(p.search(text) for p in patterns)


def classify_intent(question: str) -> IntentLabel:
    """
    Classify question intent with rule-based priority:

    pii_sensitive → advisory → comparison → performance → out_of_scope → factual
    """
    raw = question or ""
    if contains_pii(raw):
        return "pii_sensitive"

    text = _normalize(raw)
    if not text:
        return "out_of_scope"

    if _has_any_phrase(text, _ADVISORY_PHRASES) or _has_any_pattern(
        raw, _ADVISORY_PATTERNS
    ):
        return "advisory"

    if _has_any_phrase(text, _COMPARISON_PHRASES) or _has_any_pattern(
        raw, _COMPARISON_PATTERNS
    ):
        return "comparison"

    if _has_any_phrase(text, _PERFORMANCE_PHRASES) or _has_any_pattern(
        raw, _PERFORMANCE_PATTERNS
    ):
        return "performance"

    if _has_any_phrase(text, _OUT_OF_SCOPE_PHRASES) or _has_any_pattern(
        raw, _OUT_OF_SCOPE_PATTERNS
    ):
        return "out_of_scope"

    return "factual"
