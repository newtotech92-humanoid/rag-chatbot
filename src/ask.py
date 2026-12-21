"""Orchestrator: PII → intent → (refusal | performance | RAG)."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from src.config import get_scheme_by_id, load_config
from src.generation.formatter import (
    format_answer,
    format_insufficient,
    format_performance_redirect,
    format_pii_refusal,
    format_refusal,
    render_cli,
)
from src.generation.generator import Generator
from src.generation.prompts import DISCLAIMER
from src.retrieval.attr_hints import hint_attr
from src.retrieval.retriever import Retriever, ScoredChunk, get_retriever
from src.retrieval.scheme_resolver import resolve_scheme_id
from src.safety.intent import classify_intent
from src.safety.pii import contains_pii, detect_pii
from src.safety.validate import validate_response

logger = logging.getLogger(__name__)


def _fallback_source_url(
    config: dict[str, Any],
    scheme_id: str | None,
) -> tuple[str, str]:
    """Return (source_url, last_updated) when retrieval is empty."""
    if scheme_id:
        scheme = get_scheme_by_id(config, scheme_id)
        if scheme:
            return str(scheme.get("url") or ""), ""
    edu = config.get("refusal", {}).get(
        "educational_url", "https://www.amfiindia.com/investor-corner"
    )
    return str(edu), ""


def _load_processed_record(
    config: dict[str, Any],
    scheme_id: str,
) -> dict[str, Any] | None:
    processed_dir = Path(config["paths"]["processed_dir"])
    path = processed_dir / f"{scheme_id}.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def resolve_performance_link(
    config: dict[str, Any],
    scheme_id: str | None,
) -> tuple[str, str, str | None]:
    """
    Resolve (url, last_updated, scheme_id) for a performance redirect.

    Prefer ``factsheet_url`` from processed JSON; else scheme ``source_url`` /
    corpus config URL. Falls back to educational URL when no scheme is known.
    """
    edu = str(
        config.get("refusal", {}).get(
            "educational_url", "https://www.amfiindia.com/investor-corner"
        )
    )
    if not scheme_id:
        return edu, "", None

    record = _load_processed_record(config, scheme_id)
    last_updated = ""
    url = ""
    if record:
        last_updated = str(record.get("last_updated_from_sources") or "")
        factsheet = str(record.get("factsheet_url") or "").strip()
        source = str(record.get("source_url") or "").strip()
        url = factsheet or source

    if not url:
        scheme = get_scheme_by_id(config, scheme_id)
        if scheme:
            url = str(scheme.get("url") or "").strip()

    return (url or edu), last_updated, scheme_id


def ask(
    question: str,
    *,
    config: dict[str, Any] | None = None,
    retriever: Retriever | None = None,
    generator: Generator | None = None,
    context_scheme_id: str | None = None,
) -> dict[str, Any]:
    """
    Answer with compliance gates before RAG.

    Order: PII → Intent → (refusal | performance redirect | retrieve→generate).

    ``context_scheme_id`` lets follow-ups ("what is its exit load?") inherit the
    scheme from earlier in a chat thread; a scheme named in the question wins.
    """
    cfg = config or load_config()
    if context_scheme_id and get_scheme_by_id(cfg, context_scheme_id) is None:
        context_scheme_id = None
    disclaimer = cfg.get("disclaimer") or DISCLAIMER
    max_sentences = int(cfg["generation"]["max_sentences"])
    educational_url = str(
        cfg.get("refusal", {}).get(
            "educational_url", "https://www.amfiindia.com/investor-corner"
        )
    )

    # --- [1] PII gate (never log raw question body on hit) ---
    if contains_pii(question):
        categories = [h.category for h in detect_pii(question)]
        logger.info("ask blocked: pii_sensitive categories=%s", categories)
        return format_pii_refusal(
            educational_url=educational_url,
            disclaimer=disclaimer,
        )

    # --- [2] Intent gate ---
    intent = classify_intent(question)
    scheme_id = resolve_scheme_id(question, cfg) or context_scheme_id
    attr = hint_attr(question)
    logger.info(
        "ask intent=%s scheme=%s attr=%s context=%s",
        intent,
        scheme_id,
        attr,
        context_scheme_id,
    )

    if intent in ("advisory", "comparison", "out_of_scope", "pii_sensitive"):
        return format_refusal(
            educational_url=educational_url,
            disclaimer=disclaimer,
            scheme_id=scheme_id,
        )

    if intent == "performance":
        url, last_updated, sid = resolve_performance_link(cfg, scheme_id)
        return format_performance_redirect(
            factsheet_url=url,
            disclaimer=disclaimer,
            scheme_id=sid,
            last_updated=last_updated,
        )

    # --- [3] Factual RAG path ---
    engine = retriever or get_retriever()
    chunks: list[ScoredChunk] = engine.retrieve(
        question, context_scheme_id=context_scheme_id
    )

    if not chunks:
        source_url, last_updated = _fallback_source_url(cfg, scheme_id)
        response = format_insufficient(
            source_url=source_url or educational_url,
            disclaimer=disclaimer,
            scheme_id=scheme_id,
            last_updated=last_updated,
        )
        return validate_response(
            response,
            [],
            max_sentences=max_sentences,
            educational_url=educational_url,
            disclaimer=disclaimer,
        )

    gen = generator or Generator(cfg)
    raw = gen.generate(question, chunks)
    response = format_answer(
        raw,
        chunks,
        disclaimer=disclaimer,
        max_sentences=max_sentences,
        scheme_id=scheme_id,
    )
    validated = validate_response(
        response,
        chunks,
        max_sentences=max_sentences,
        educational_url=educational_url,
        disclaimer=disclaimer,
    )
    logger.debug(
        "ask scheme=%s attr=%s hits=%s type=%s",
        scheme_id,
        attr,
        [c.id for c in chunks],
        validated.get("type"),
    )
    return validated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Facts-only FAQ ask CLI (PII → intent → RAG)"
    )
    parser.add_argument(
        "question",
        nargs="?",
        help="Question to ask (or pass via --question)",
    )
    parser.add_argument("-q", "--question", dest="question_flag", help="Question text")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print canonical JSON envelope instead of CLI card",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    question = args.question_flag or args.question
    if not question:
        parser.error("Pass a question as a positional argument or via --question")

    try:
        response = ask(question)
    except Exception as exc:  # noqa: BLE001
        # Avoid echoing the raw question (may contain PII)
        logger.exception("ask failed: %s", type(exc).__name__)
        return 1

    if args.json:
        print(json.dumps(response, indent=2, ensure_ascii=False))
    else:
        print(render_cli(response), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
