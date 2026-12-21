"""FastAPI endpoint tests for Phase 4."""

from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.app import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ui_root_serves_html():
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
    body = response.text
    assert "HDFC Mutual Fund FAQ Assistant" in body
    assert "Facts-only. No investment advice." in body
    assert "/ask" in body
    assert "./config.js" in body or "config.js" in body


def test_config_js_served():
    response = client.get("/config.js")
    assert response.status_code == 200
    assert "javascript" in response.headers.get("content-type", "")
    assert "API_BASE_URL" in response.text


def test_api_only_root_when_serve_ui_disabled(monkeypatch):
    monkeypatch.setenv("SERVE_UI", "false")
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "hdfc-mf-faq-api"
    assert "/ask" in body["endpoints"]


def test_meta_shape():
    response = client.get("/meta")
    assert response.status_code == 200
    body = response.json()
    assert body["amc"]
    assert "Facts-only" in body["disclaimer"]
    assert len(body["example_questions"]) >= 3
    assert len(body["schemes"]) == 5
    assert {"scheme_id", "scheme_name", "url"} <= set(body["schemes"][0].keys())


def test_ask_refusal_advisory():
    response = client.post(
        "/ask",
        json={"question": "Should I invest in HDFC Mid Cap Fund Direct Growth?"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "refusal"
    assert body["citation_url"]
    assert "Facts-only" in body["disclaimer"]


def test_ask_factual_mocked():
    fake = {
        "type": "answer",
        "text": "The expense ratio is 1%.",
        "citation_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
        "last_updated_from_sources": "2026-12-12",
        "disclaimer": "Facts-only. No investment advice.",
        "scheme_id": "hdfc-large-cap-fund-direct-growth",
    }
    with patch("src.api.app.ask", return_value=fake):
        response = client.post(
            "/ask",
            json={
                "question": "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
            },
        )
    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "answer"
    assert body["text"] == fake["text"]
    assert body["citation_url"] == fake["citation_url"]


def test_ask_follow_up_with_thread_context():
    response = client.post(
        "/ask",
        json={
            "question": "What is its minimum SIP?",
            "context_scheme_id": "hdfc-silver-etf-fof-direct-growth",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "answer"
    assert body["scheme_id"] == "hdfc-silver-etf-fof-direct-growth"
    assert "hdfc-silver-etf-fof-direct-growth" in body["citation_url"]


def test_ask_ignores_unknown_thread_context():
    response = client.post(
        "/ask",
        json={
            "question": "What is the benchmark of HDFC Large Cap Fund?",
            "context_scheme_id": "not-a-real-scheme",
        },
    )
    assert response.status_code == 200
    assert response.json()["scheme_id"] == "hdfc-large-cap-fund-direct-growth"


def test_ask_rejects_empty_question():
    response = client.post("/ask", json={"question": "   "})
    assert response.status_code == 422


def test_ask_performance_redirect():
    response = client.post(
        "/ask",
        json={
            "question": "What returns did HDFC Large Cap Fund give in the last 5 years?"
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "refusal"
    assert "calculate" in body["text"].lower() or "performance" in body["text"].lower()
