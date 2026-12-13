"""Load project configuration from config.yaml and environment variables."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


def _require(mapping: dict[str, Any], key: str, ctx: str) -> Any:
    if key not in mapping:
        raise KeyError(f"Missing required key '{key}' in {ctx}")
    return mapping[key]


def _validate_config(data: dict[str, Any]) -> dict[str, Any]:
    _require(data, "amc", "config")
    _require(data, "disclaimer", "config")
    retrieval = _require(data, "retrieval", "config")
    _require(retrieval, "top_k", "retrieval")
    _require(retrieval, "min_score", "retrieval")
    generation = _require(data, "generation", "config")
    _require(generation, "max_sentences", "generation")
    _require(generation, "temperature", "generation")
    generation.setdefault("max_tokens", 512)
    generation.setdefault("context_chunks", 2)
    limits = data.setdefault("llm_limits", {})
    limits.setdefault("requests_per_minute", 30)
    limits.setdefault("requests_per_day", 1000)
    limits.setdefault("tokens_per_minute", 8000)
    limits.setdefault("tokens_per_day", 200_000)
    refusal = _require(data, "refusal", "config")
    _require(refusal, "educational_url", "refusal")
    corpus = _require(data, "corpus", "config")
    if not isinstance(corpus, list) or len(corpus) == 0:
        raise ValueError("config.corpus must be a non-empty list")
    for i, scheme in enumerate(corpus):
        ctx = f"corpus[{i}]"
        _require(scheme, "scheme_id", ctx)
        _require(scheme, "scheme_name", ctx)
        _require(scheme, "url", ctx)
    _require(data, "example_questions", "config")
    if len(data["example_questions"]) < 3:
        raise ValueError("config.example_questions must include at least 3 questions")
    return data


@lru_cache(maxsize=1)
def load_config(config_path: str | None = None) -> dict[str, Any]:
    """
    Load YAML config and overlay LLM/embedding settings from the environment.

    Returns a dict suitable for the rest of the app. Cached after first load.
    """
    load_dotenv(PROJECT_ROOT / ".env")

    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    if not path.is_file():
        raise FileNotFoundError(f"Config file not found: {path}")

    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    if not isinstance(data, dict):
        raise ValueError("config.yaml must contain a top-level mapping")

    data = _validate_config(data)

    # Resolve data paths relative to project root
    paths = data.setdefault(
        "paths",
        {
            "raw_dir": "data/raw",
            "processed_dir": "data/processed",
            "index_dir": "data/index",
        },
    )
    for key in ("raw_dir", "processed_dir", "index_dir"):
        rel = paths.get(key)
        if rel:
            p = Path(rel)
            paths[key] = str(p if p.is_absolute() else PROJECT_ROOT / p)

    data["project_root"] = str(PROJECT_ROOT)
    provider = os.getenv("LLM_PROVIDER", "groq")
    default_model = (
        "openai/gpt-oss-120b" if provider == "groq" else "gpt-4o-mini"
    )
    data["env"] = {
        "llm_provider": provider,
        "llm_api_key": os.getenv("LLM_API_KEY", ""),
        "llm_model": os.getenv("LLM_MODEL", default_model),
        "llm_base_url": os.getenv("LLM_BASE_URL", ""),
        "embedding_model": os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
    }
    return data


def get_scheme_by_id(config: dict[str, Any], scheme_id: str) -> dict[str, Any] | None:
    """Return a corpus scheme entry by scheme_id, or None."""
    for scheme in config.get("corpus", []):
        if scheme.get("scheme_id") == scheme_id:
            return scheme
    return None


def clear_config_cache() -> None:
    """Clear cached config (useful in tests)."""
    load_config.cache_clear()
