"""Unit tests for response formatter and validator."""

from __future__ import annotations

from src.generation.formatter import (
    cap_sentences,
    format_answer,
    format_performance_redirect,
    format_pii_refusal,
    format_refusal,
    split_sentences,
    strip_urls,
)
from src.retrieval.retriever import ScoredChunk
from src.safety.validate import contains_advice, validate_response


def _chunk(**kwargs) -> ScoredChunk:
    meta = {
        "scheme_id": "hdfc-large-cap-fund-direct-growth",
        "attr": "expense_ratio",
        "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
        "last_updated_from_sources": "2026-12-12",
    }
    meta.update(kwargs.pop("metadata", {}))
    return ScoredChunk(
        id=kwargs.get("id", "hdfc-large-cap-fund-direct-growth__expense_ratio"),
        text=kwargs.get(
            "text",
            "HDFC Large Cap Fund Direct Growth. Expense ratio: 1%.",
        ),
        metadata=meta,
        score=kwargs.get("score", 0.9),
        raw_score=kwargs.get("raw_score", 0.85),
    )


def test_cap_sentences_limits_to_three():
    text = "One. Two. Three. Four. Five."
    assert split_sentences(cap_sentences(text, 3)) == ["One.", "Two.", "Three."]


def test_format_answer_attaches_single_citation():
    chunk = _chunk()
    out = format_answer(
        "The expense ratio is 1%. Extra https://evil.example.com should go.",
        [chunk],
    )
    assert out["type"] == "answer"
    assert out["citation_url"] == chunk.metadata["source_url"]
    assert "evil.example.com" not in out["text"]
    assert out["last_updated_from_sources"] == "2026-12-12"
    assert out["scheme_id"] == "hdfc-large-cap-fund-direct-growth"
    assert "https://" not in out["text"]


def test_validate_flags_advice():
    chunk = _chunk()
    response = format_answer("You should invest in this fund now.", [chunk])
    out = validate_response(
        response,
        [chunk],
        educational_url="https://www.amfiindia.com/investor-corner",
    )
    assert out["type"] == "refusal"
    assert contains_advice("you should invest")


def test_validate_ungrounded_number_fallback():
    chunk = _chunk()
    response = format_answer("The expense ratio is 9.99%.", [chunk])
    out = validate_response(response, [chunk])
    assert "do not have that fact" in out["text"].lower() or "not found" in out[
        "text"
    ].lower() or "current sources" in out["text"].lower()


def test_strip_urls():
    assert strip_urls("See https://example.com/a for details.") == "See for details."


def test_format_refusal_envelope():
    out = format_refusal(
        educational_url="https://www.amfiindia.com/investor-corner",
    )
    assert out["type"] == "refusal"
    assert out["citation_url"] == "https://www.amfiindia.com/investor-corner"
    assert "https://" not in out["text"] or "amfiindia" not in out["text"]


def test_format_pii_refusal_envelope():
    out = format_pii_refusal(
        educational_url="https://www.amfiindia.com/investor-corner",
    )
    assert out["type"] == "refusal"
    assert "personal" in out["text"].lower() or "pan" in out["text"].lower()


def test_format_performance_redirect_envelope():
    out = format_performance_redirect(
        factsheet_url="https://www.hdfcfund.com/example",
        scheme_id="hdfc-multi-cap-fund-direct-growth",
    )
    assert out["type"] == "refusal"
    assert out["citation_url"] == "https://www.hdfcfund.com/example"
    assert "do not calculate" in out["text"].lower()


def test_validate_skips_advice_scan_on_refusal():
    refusal = format_refusal(
        educational_url="https://www.amfiindia.com/investor-corner",
    )
    # Refusal body mentions investment advice limitation — must stay refusal
    out = validate_response(
        refusal,
        [],
        educational_url="https://www.amfiindia.com/investor-corner",
    )
    assert out["type"] == "refusal"
