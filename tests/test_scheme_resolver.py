"""Unit tests for scheme alias resolution."""

from __future__ import annotations

from src.config import load_config
from src.retrieval.scheme_resolver import resolve_scheme_id


def test_resolves_all_five_schemes_via_aliases():
    cfg = load_config()
    cases = {
        "What is the SIP for HDFC Mid Cap Fund?": "hdfc-mid-cap-fund-direct-growth",
        "exit load smallcap direct": "hdfc-small-cap-fund-direct-growth",
        "expense ratio of HDFC Large Cap Fund Direct Growth": (
            "hdfc-large-cap-fund-direct-growth"
        ),
        "NAV of silver etf fof": "hdfc-silver-etf-fof-direct-growth",
        "riskometer of multicap fund": "hdfc-multi-cap-fund-direct-growth",
    }
    for question, expected in cases.items():
        assert resolve_scheme_id(question, cfg) == expected, question


def test_ambiguous_equal_length_aliases_returns_none():
    cfg = load_config()
    # "smallcap" and "largecap" are both length 8 → ambiguous
    assert resolve_scheme_id("smallcap versus largecap", cfg) is None


def test_no_scheme_returns_none():
    cfg = load_config()
    assert resolve_scheme_id("How do I download capital gains statements?", cfg) is None
