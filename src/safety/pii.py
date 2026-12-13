"""Detect PII-like patterns and refuse without logging secrets."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Synthetic / pattern-only detectors — never store matched raw text in logs.


@dataclass(frozen=True)
class PiiHit:
    """A PII-shaped match category (no raw payload)."""

    category: str


# PAN: 5 letters + 4 digits + 1 letter (e.g. ABCDE1234F) — synthetic test values only
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)

# Aadhaar-like: 12 digits, often grouped 4-4-4
_AADHAAR_RE = re.compile(
    r"(?<!\d)(?:\d{4}[\s-]?){2}\d{4}(?!\d)"
)

# Indian mobile: optional +91 / 0, then 10 digits starting 6–9
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?91[\s-]?)?0?[6-9]\d{9}(?!\d)"
)

# Email
_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)

# OTP-like: "otp" / "one time" near 4–8 digits, or bare 6-digit codes with otp context
_OTP_CONTEXT_RE = re.compile(
    r"(?:\botp\b|\bone[\s-]?time(?:\s+password|\s+pin)?\b).{0,24}?\b\d{4,8}\b"
    r"|\b\d{4,8}\b.{0,24}?(?:\botp\b|\bone[\s-]?time)",
    re.I,
)

# Account / folio-like long digit runs (9–18 digits), excluding Aadhaar-length handled above
_ACCOUNT_RE = re.compile(
    r"(?:(?:account|a/?c|folio|bank)\s*(?:no\.?|number|#)?\s*[:\-]?\s*)"
    r"(\d[\d\s-]{7,22}\d)",
    re.I,
)
# Bare long account-ish numbers when labeled nearby already covered;
# also catch standalone 11–18 digit runs (not phone/aadhaar)
_LONG_DIGIT_RE = re.compile(r"(?<!\d)\d{11,18}(?!\d)")


def _normalize_digits(text: str) -> str:
    return re.sub(r"[\s-]", "", text)


def detect_pii(text: str) -> list[PiiHit]:
    """
    Return categories of PII-like patterns found in ``text``.

    Does not return the matched substrings (avoid accidental logging of secrets).
    """
    if not text or not text.strip():
        return []

    hits: list[PiiHit] = []
    seen: set[str] = set()

    def add(category: str) -> None:
        if category not in seen:
            seen.add(category)
            hits.append(PiiHit(category=category))

    if _PAN_RE.search(text):
        add("pan")
    if _EMAIL_RE.search(text):
        add("email")
    if _OTP_CONTEXT_RE.search(text):
        add("otp")
    if _PHONE_RE.search(text):
        add("phone")

    # Aadhaar: 12 digits after stripping separators
    for match in _AADHAAR_RE.finditer(text):
        digits = _normalize_digits(match.group(0))
        if len(digits) == 12 and not digits.startswith("0"):
            add("aadhaar")
            break

    if _ACCOUNT_RE.search(text):
        add("account")
    elif _LONG_DIGIT_RE.search(text):
        # Avoid double-counting pure Aadhaar (12) already flagged
        for match in _LONG_DIGIT_RE.finditer(text):
            n = len(match.group(0))
            if n == 12 and "aadhaar" in seen:
                continue
            if n >= 11:
                add("account")
                break

    return hits


def contains_pii(text: str) -> bool:
    """True if any PII-like pattern is present."""
    return bool(detect_pii(text))
