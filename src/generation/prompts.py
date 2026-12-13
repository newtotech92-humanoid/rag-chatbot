"""Frozen compliance copy and prompt templates for the facts-only assistant."""

from __future__ import annotations

DISCLAIMER = "Facts-only. No investment advice."

# ---------------------------------------------------------------------------
# UI example questions (also mirrored in config.yaml)
# ---------------------------------------------------------------------------

EXAMPLE_QUESTIONS: list[str] = [
    "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
    "What is the exit load for HDFC Small Cap Fund Direct Growth?",
    "What is the riskometer of HDFC Multi Cap Fund Direct Growth?",
]

# ---------------------------------------------------------------------------
# System prompt — grounded, facts-only generation
# ---------------------------------------------------------------------------

# Kept short on purpose — Groq TPM budget (~8K/min) needs lean prompts.
SYSTEM_PROMPT = """Facts-only HDFC mutual-fund FAQ helper.
Use ONLY the Context. If the fact is missing, say you do not have it in the current sources.
At most 3 short sentences. No advice, rankings, comparisons, return math, or PII.
Do not add URLs or a last-updated footer (the app adds those).
"""

USER_PROMPT_TEMPLATE = """Context:
{context}

Q: {question}
A (facts only):
"""

# ---------------------------------------------------------------------------
# Refusal — advisory / comparison / out-of-scope
# ---------------------------------------------------------------------------

REFUSAL_TEMPLATE = """I can only answer objective, factual questions about the listed HDFC mutual fund schemes \
(for example expense ratio, exit load, minimum SIP, riskometer, or benchmark). \
I cannot provide investment advice, opinions, or fund comparisons. \
For investor education, use the AMFI investor-corner link provided as the source citation.

Facts-only. No investment advice."""

# ---------------------------------------------------------------------------
# Performance redirect — no return calculations
# ---------------------------------------------------------------------------

PERFORMANCE_REDIRECT_TEMPLATE = """I do not calculate or quote performance returns. \
Please see the official scheme factsheet or source page linked in the source citation for performance data.

Facts-only. No investment advice."""

# ---------------------------------------------------------------------------
# PII refusal
# ---------------------------------------------------------------------------

PII_REFUSAL_TEMPLATE = """Please do not share personal or account details such as PAN, Aadhaar, \
account numbers, OTPs, email addresses, or phone numbers. \
I only answer public, factual mutual fund scheme questions and do not collect or store personal data.

Facts-only. No investment advice."""

# ---------------------------------------------------------------------------
# Insufficient evidence fallback
# ---------------------------------------------------------------------------

INSUFFICIENT_CONTEXT_TEMPLATE = """I do not have that fact in the current sources for this scheme. \
You can verify details on the scheme page linked in the source citation.

Facts-only. No investment advice."""


def render_refusal(educational_url: str = "") -> str:
    # educational_url is attached as citation_url by the formatter; kept for API compat
    _ = educational_url
    return REFUSAL_TEMPLATE


def render_performance_redirect(factsheet_url: str = "") -> str:
    # factsheet_url is attached as citation_url by the formatter; kept for API compat
    _ = factsheet_url
    return PERFORMANCE_REDIRECT_TEMPLATE


def render_pii_refusal() -> str:
    return PII_REFUSAL_TEMPLATE


def render_insufficient_context(source_url: str = "") -> str:
    _ = source_url
    return INSUFFICIENT_CONTEXT_TEMPLATE


def build_user_prompt(context: str, question: str) -> str:
    return USER_PROMPT_TEMPLATE.format(context=context, question=question)
