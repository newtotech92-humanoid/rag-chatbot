"""Tests for Groq token budget limiter and lean context selection."""

from __future__ import annotations

import pytest

from src.generation.generator import format_context, select_context_chunks
from src.generation.rate_limit import (
    RateLimitExceeded,
    TokenBudgetLimiter,
    estimate_tokens,
    reset_limiter_for_tests,
)
from src.retrieval.retriever import ScoredChunk


@pytest.fixture(autouse=True)
def _reset_limiter():
    reset_limiter_for_tests()
    yield
    reset_limiter_for_tests()


def _chunk(attr: str = "expense_ratio", **kwargs) -> ScoredChunk:
    meta = {
        "scheme_id": "hdfc-large-cap-fund-direct-growth",
        "scheme_name": "HDFC Large Cap Fund Direct Growth",
        "attr": attr,
        "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    }
    meta.update(kwargs.pop("metadata", {}))
    return ScoredChunk(
        id=kwargs.get("id", f"id__{attr}"),
        text=kwargs.get(
            "text",
            "HDFC Large Cap Fund Direct Growth. Expense ratio: 1%. Source page: https://x.test",
        ),
        metadata=meta,
        score=kwargs.get("score", 0.9),
        raw_score=kwargs.get("raw_score", 0.85),
    )


def test_estimate_tokens_positive():
    assert estimate_tokens("expense ratio 1%") >= 2


def test_rpm_limit():
    limiter = TokenBudgetLimiter(
        requests_per_minute=2,
        requests_per_day=100,
        tokens_per_minute=10_000,
        tokens_per_day=100_000,
    )
    limiter.check(10)
    limiter.record(10)
    limiter.check(10)
    limiter.record(10)
    with pytest.raises(RateLimitExceeded) as exc:
        limiter.check(10)
    assert exc.value.kind == "rpm"


def test_tpm_limit():
    limiter = TokenBudgetLimiter(
        requests_per_minute=30,
        requests_per_day=1000,
        tokens_per_minute=100,
        tokens_per_day=200_000,
    )
    limiter.check(80)
    limiter.record(80)
    with pytest.raises(RateLimitExceeded) as exc:
        limiter.check(50)
    assert exc.value.kind == "tpm"


def test_select_context_prefers_single_attr_chunk():
    chunks = [
        _chunk("expense_ratio"),
        _chunk("benchmark", text="Benchmark: NIFTY 100."),
        _chunk("overview", text="Overview text."),
    ]
    selected = select_context_chunks(chunks, max_chunks=2)
    assert len(selected) == 1
    assert selected[0].metadata["attr"] == "expense_ratio"


def test_select_context_allows_two_for_overview():
    chunks = [
        _chunk("overview", text="Overview of the scheme."),
        _chunk("expense_ratio"),
    ]
    selected = select_context_chunks(chunks, max_chunks=2)
    assert len(selected) == 2


def test_format_context_strips_source_and_stays_compact():
    ctx = format_context([_chunk()])
    assert "Source page" not in ctx
    assert "score=" not in ctx
    assert "expense_ratio" in ctx
    assert "1%" in ctx
