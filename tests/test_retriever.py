"""Retrieval regression tests against the committed chunk index."""

from __future__ import annotations

import pytest

from src.config import load_config
from src.ask import ask
from src.retrieval.retriever import Retriever, tokenize


@pytest.fixture(scope="module")
def retriever() -> Retriever:
    return Retriever(load_config())


def test_tokenize_drops_stopwords_urls_and_plurals():
    tokens = tokenize("What are the exit loads? https://groww.in/x")
    assert tokens == ["exit", "load"]


def test_scheme_without_attr_prefers_overview(retriever: Retriever):
    hits = retriever.retrieve("Tell me about HDFC Small Cap Fund")
    assert hits
    assert hits[0].metadata["scheme_id"] == "hdfc-small-cap-fund-direct-growth"
    assert hits[0].metadata["attr"] == "overview"


def test_follow_up_uses_thread_scheme(retriever: Retriever):
    hits = retriever.retrieve(
        "What is its exit load?",
        context_scheme_id="hdfc-mid-cap-fund-direct-growth",
    )
    assert hits
    assert hits[0].id == "hdfc-mid-cap-fund-direct-growth__exit_load"


def test_scheme_in_question_overrides_thread_scheme(retriever: Retriever):
    hits = retriever.retrieve(
        "What is the exit load of HDFC Small Cap Fund?",
        context_scheme_id="hdfc-mid-cap-fund-direct-growth",
    )
    assert hits
    assert hits[0].metadata["scheme_id"] == "hdfc-small-cap-fund-direct-growth"


def test_off_topic_question_returns_no_hits(retriever: Retriever):
    assert retriever.retrieve("zzzz qqqq unrelated xyzzy") == []


def test_large_cap_expense_ratio_is_rank_one(retriever: Retriever):
    hits = retriever.retrieve(
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
    )
    assert hits, "expected retrieval hits"
    assert hits[0].id == "hdfc-large-cap-fund-direct-growth__expense_ratio"
    assert hits[0].metadata["scheme_id"] == "hdfc-large-cap-fund-direct-growth"


def test_large_cap_benchmark_is_rank_one(retriever: Retriever):
    hits = retriever.retrieve("What is the benchmark of HDFC Large Cap Fund?")
    assert hits
    assert hits[0].id == "hdfc-large-cap-fund-direct-growth__benchmark"


def test_process_question_hits_shared_chunk(retriever: Retriever):
    hits = retriever.retrieve("How do I download capital gains statements?")
    assert hits
    assert hits[0].id == "corpus-shared__process"


@pytest.mark.parametrize(
    ("question", "scheme_id", "attr"),
    [
        (
            "What is the exit load for HDFC Small Cap Fund Direct Growth?",
            "hdfc-small-cap-fund-direct-growth",
            "exit_load",
        ),
        (
            "What is the riskometer of HDFC Multi Cap Fund Direct Growth?",
            "hdfc-multi-cap-fund-direct-growth",
            "riskometer",
        ),
        (
            "What is the minimum SIP for HDFC Mid Cap Fund?",
            "hdfc-mid-cap-fund-direct-growth",
            "min_sip",
        ),
        (
            "What is the NAV of HDFC Silver ETF FoF Direct Growth?",
            "hdfc-silver-etf-fof-direct-growth",
            "nav",
        ),
    ],
)
def test_scheme_attr_questions(
    retriever: Retriever, question: str, scheme_id: str, attr: str
):
    hits = retriever.retrieve(question)
    assert hits
    assert hits[0].metadata["scheme_id"] == scheme_id
    assert hits[0].metadata["attr"] == attr


def test_ask_empty_retrieval_does_not_invent_ratios(retriever: Retriever):
    # Gibberish with no scheme/attr → likely empty or weak; force empty via high threshold
    cfg = load_config()
    cfg = {
        **cfg,
        "retrieval": {**cfg["retrieval"], "min_score": 0.99},
    }
    tight = Retriever(cfg)
    response = ask(
        "zzzz qqqq unrelated xyzzy",
        config=cfg,
        retriever=tight,
    )
    text = response["text"].lower()
    assert "expense ratio" not in text or "do not have" in text or "current sources" in text
    assert response["citation_url"]
    assert len(response["text"].split(".")) <= 5  # ≤3 sentences + disclaimer bits OK
