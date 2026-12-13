"""Unit tests for attribute hint mapping."""

from __future__ import annotations

import pytest

from src.retrieval.attr_hints import hint_attr


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("What is the expense ratio of HDFC Large Cap?", "expense_ratio"),
        ("Tell me the ER for mid cap", "expense_ratio"),
        ("What is the exit load for small cap?", "exit_load"),
        ("Minimum SIP amount?", "min_sip"),
        ("What is the riskometer?", "riskometer"),
        ("Latest NAV of silver ETF?", "nav"),
        ("What is the AUM / fund size?", "aum"),
        ("Which benchmark does it track?", "benchmark"),
        ("Is there a lock-in period?", "lock_in"),
        ("How do I download capital gains statements?", "process"),
        ("Give me an overview of the fund", "overview"),
        ("Hello there", None),
    ],
)
def test_hint_attr(question: str, expected: str | None):
    assert hint_attr(question) == expected
