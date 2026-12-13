"""Integration smoke tests for ask(): factual vs refusal (mocked LLM/retriever)."""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import MagicMock

import pytest

from src.ask import ask, resolve_performance_link
from src.config import load_config
from src.retrieval.retriever import ScoredChunk


@pytest.fixture
def config() -> dict[str, Any]:
    return load_config()


def _chunk(
    scheme_id: str = "hdfc-large-cap-fund-direct-growth",
    attr: str = "expense_ratio",
    text: str = "HDFC Large Cap Fund Direct Growth. Expense ratio: 1%.",
    source_url: str = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
) -> ScoredChunk:
    return ScoredChunk(
        id=f"{scheme_id}__{attr}",
        text=text,
        metadata={
            "scheme_id": scheme_id,
            "attr": attr,
            "source_url": source_url,
            "last_updated_from_sources": "2026-12-12",
            "factsheet_url": "",
            "amc": "HDFC Mutual Fund",
        },
        score=0.95,
        raw_score=0.9,
    )


def test_advisory_refused_without_rag(config, caplog):
    retriever = MagicMock()
    generator = MagicMock()
    with caplog.at_level(logging.INFO):
        out = ask(
            "Should I invest in HDFC Mid Cap Fund Direct Growth?",
            config=config,
            retriever=retriever,
            generator=generator,
        )
    assert out["type"] == "refusal"
    assert "amfiindia.com" in out["citation_url"]
    assert "investment advice" in out["text"].lower() or "cannot provide" in out[
        "text"
    ].lower()
    retriever.retrieve.assert_not_called()
    generator.generate.assert_not_called()


def test_comparison_refused(config):
    retriever = MagicMock()
    out = ask(
        "Which fund is better: HDFC Mid Cap or HDFC Large Cap?",
        config=config,
        retriever=retriever,
        generator=MagicMock(),
    )
    assert out["type"] == "refusal"
    retriever.retrieve.assert_not_called()


def test_performance_redirect_no_calc(config):
    retriever = MagicMock()
    generator = MagicMock()
    out = ask(
        "What returns did HDFC Large Cap Fund give in the last 5 years?",
        config=config,
        retriever=retriever,
        generator=generator,
    )
    assert out["type"] == "refusal"
    assert "do not calculate" in out["text"].lower() or "performance" in out[
        "text"
    ].lower()
    assert out["citation_url"]
    # No DIY return figures invented
    assert "%" not in out["text"] or "factsheet" in out["text"].lower()
    retriever.retrieve.assert_not_called()
    generator.generate.assert_not_called()


def test_performance_uses_factsheet_when_available(config):
    """Multi Cap has factsheet_url in processed JSON."""
    out = ask(
        "What is the 3 year return of HDFC Multi Cap Fund Direct Growth?",
        config=config,
        retriever=MagicMock(),
        generator=MagicMock(),
    )
    assert out["type"] == "refusal"
    assert "hdfcfund.com" in out["citation_url"] or "groww.in" in out["citation_url"]


def test_pii_refused_without_logging_secret(config, caplog):
    secret = "ABCDE1234F"
    retriever = MagicMock()
    with caplog.at_level(logging.DEBUG):
        out = ask(
            f"My PAN is {secret}, show my folio balance",
            config=config,
            retriever=retriever,
            generator=MagicMock(),
        )
    assert out["type"] == "refusal"
    assert "personal" in out["text"].lower() or "pan" in out["text"].lower()
    retriever.retrieve.assert_not_called()
    # Raw secret must not appear in log records
    joined = " ".join(r.getMessage() for r in caplog.records)
    assert secret not in joined


def test_factual_uses_rag(config):
    chunk = _chunk()
    retriever = MagicMock()
    retriever.retrieve.return_value = [chunk]
    generator = MagicMock()
    generator.generate.return_value = "The expense ratio is 1%."

    out = ask(
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        config=config,
        retriever=retriever,
        generator=generator,
    )
    assert out["type"] == "answer"
    assert out["citation_url"] == chunk.metadata["source_url"]
    assert "1%" in out["text"]
    retriever.retrieve.assert_called_once()
    generator.generate.assert_called_once()


def test_post_llm_advice_converted_to_refusal(config):
    chunk = _chunk()
    retriever = MagicMock()
    retriever.retrieve.return_value = [chunk]
    generator = MagicMock()
    generator.generate.return_value = "You should invest in this fund now."

    out = ask(
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        config=config,
        retriever=retriever,
        generator=generator,
    )
    assert out["type"] == "refusal"


def test_resolve_performance_link_fallback(config):
    url, _, sid = resolve_performance_link(
        config, "hdfc-large-cap-fund-direct-growth"
    )
    assert sid == "hdfc-large-cap-fund-direct-growth"
    assert url.startswith("http")
