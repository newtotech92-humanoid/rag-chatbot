"""Map question wording to a preferred chunk attribute label."""

from __future__ import annotations

import re

# Longer / more specific phrases first within each attr group.
_ATTR_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "expense_ratio",
        re.compile(
            r"\b("
            r"expense\s*ratio|expense\s*ratios|total\s*expense|"
            r"\ber\b|\bter\b"
            r")\b",
            re.I,
        ),
    ),
    (
        "exit_load",
        re.compile(r"\b(exit\s*load|redemption\s*load|load\s*if\s*redeemed)\b", re.I),
    ),
    (
        "min_sip",
        re.compile(
            r"\b("
            r"min(?:imum)?\s*sip|sip\s*amount|minimum\s*sip|"
            r"start(?:ing)?\s*sip|\bsip\b"
            r")\b",
            re.I,
        ),
    ),
    (
        "riskometer",
        re.compile(r"\b(riskometer|risk\s*level|risk\s*rating|risk\s*profile)\b", re.I),
    ),
    (
        "nav",
        re.compile(r"\b(nav|net\s*asset\s*value|latest\s*nav)\b", re.I),
    ),
    (
        "aum",
        re.compile(r"\b(aum|fund\s*size|assets?\s*under\s*management)\b", re.I),
    ),
    (
        "benchmark",
        re.compile(r"\b(benchmark|benchmark\s*index)\b", re.I),
    ),
    (
        "lock_in",
        re.compile(r"\b(lock[\s-]*in|lockin)\b", re.I),
    ),
    (
        "category",
        re.compile(r"\b(categor(?:y|ies)|scheme\s*category|fund\s*category)\b", re.I),
    ),
    (
        "process",
        re.compile(
            r"\b("
            r"capital\s*gains?|account\s*statements?|download\s*statements?|"
            r"cams|kfintech|how\s+do\s+i\s+get|registrar"
            r")\b",
            re.I,
        ),
    ),
    (
        "overview",
        re.compile(
            r"\b(overview|what\s+is\s+hdfc|tell\s+me\s+about|key\s+facts)\b",
            re.I,
        ),
    ),
]


def hint_attr(question: str) -> str | None:
    """
    Return a preferred metadata ``attr`` for the question, or None.

    First matching pattern wins (patterns are ordered by specificity).
    """
    text = (question or "").strip()
    if not text:
        return None
    for attr, pattern in _ATTR_PATTERNS:
        if pattern.search(text):
            return attr
    return None
