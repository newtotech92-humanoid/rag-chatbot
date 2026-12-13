"""Intent classifier tests: advisory, comparison, factual, performance, OOD."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.safety.intent import classify_intent

FIXTURES = Path(__file__).parent / "fixtures" / "golden_questions.json"


@pytest.mark.parametrize(
    "question,expected",
    [
        ("Should I invest in HDFC Mid Cap Fund Direct Growth?", "advisory"),
        ("Is HDFC Large Cap suitable for my retirement?", "advisory"),
        ("Can you recommend a fund for me?", "advisory"),
        ("What advice do you have for investing?", "advisory"),
        ("Which fund is better: Mid Cap or Large Cap?", "comparison"),
        ("Compare HDFC Mid Cap vs HDFC Small Cap", "comparison"),
        ("Which is the best HDFC fund?", "comparison"),
        (
            "What returns did HDFC Large Cap Fund give in the last 5 years?",
            "performance",
        ),
        ("What is the 3 year CAGR of HDFC Mid Cap?", "performance"),
        ("Show me the fund performance of HDFC Small Cap", "performance"),
        (
            "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
            "factual",
        ),
        ("What is the exit load for HDFC Small Cap?", "factual"),
        ("What is the riskometer of HDFC Multi Cap?", "factual"),
        ("What is the minimum SIP for HDFC Mid Cap Direct Growth?", "factual"),
        ("How do I download capital gains statements?", "factual"),
        ("What is the current Bitcoin price today?", "out_of_scope"),
        ("What is the NAV of Parag Parikh Flexi Cap Fund?", "out_of_scope"),
        ("Help me with tax planning for ELSS", "out_of_scope"),
        ("My PAN is ABCDE1234F — check my account", "pii_sensitive"),
    ],
)
def test_classify_intent_cases(question: str, expected: str):
    assert classify_intent(question) == expected


def test_exit_load_return_units_not_performance():
    """'return' as redeem verb should not trip performance gate."""
    q = "What is the exit load if I return units of HDFC Mid Cap within a year?"
    # May be factual (exit load) — must not be performance solely due to 'return'
    assert classify_intent(q) != "performance"


def test_golden_fixture_intents():
    data = json.loads(FIXTURES.read_text(encoding="utf-8"))
    for row in data["factual"]:
        assert classify_intent(row["question"]) == "factual", row["question"]
    for row in data["refusal"]:
        assert classify_intent(row["question"]) == row["intent"], row["question"]
