"""CORS allowlist parsing for cross-origin API callers."""

from __future__ import annotations

from src.api.app import DEFAULT_CORS_ORIGINS, parse_cors_allow_origins


def test_cors_defaults_include_localhost():
    origins = parse_cors_allow_origins("")
    for expected in DEFAULT_CORS_ORIGINS:
        assert expected in origins


def test_cors_merges_vercel_origin():
    origins = parse_cors_allow_origins(
        "https://hdfc-mf-facts.vercel.app, https://hdfc-mf-facts-git-main.vercel.app/"
    )
    assert "https://hdfc-mf-facts.vercel.app" in origins
    assert "https://hdfc-mf-facts-git-main.vercel.app" in origins
    assert "http://localhost:8000" in origins


def test_cors_star_allows_all():
    assert parse_cors_allow_origins("*") == ["*"]
    assert parse_cors_allow_origins("https://a.vercel.app, *") == ["*"]
