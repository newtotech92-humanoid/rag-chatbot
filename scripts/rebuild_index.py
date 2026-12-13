#!/usr/bin/env python3
"""Rebuild the FAQ corpus index end-to-end: fetch → extract → chunk → FAISS index."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

# Allow running as: py -3 scripts/rebuild_index.py
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import load_config
from src.ingestion.build_index import build_index
from src.ingestion.extract import extract_all
from src.ingestion.fetch import fetch_all

logger = logging.getLogger("rebuild_index")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "One-command corpus rebuild: fetch allowlisted pages, extract facts, "
            "chunk, embed, and persist the FAISS index."
        )
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Reuse existing data/raw HTML (skip network download)",
    )
    parser.add_argument(
        "--skip-extract",
        action="store_true",
        help="Reuse existing data/processed JSON (skip HTML parsing)",
    )
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help="During fetch/extract, attempt remaining schemes after a failure",
    )
    parser.add_argument(
        "--no-jsonl",
        action="store_true",
        help="Do not write data/processed/chunks.jsonl",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    fail_fast = not args.continue_on_error

    try:
        config = load_config()
        logger.info("AMC=%s schemes=%s", config["amc"], len(config["corpus"]))

        if args.skip_fetch:
            logger.info("Skipping fetch (--skip-fetch)")
        else:
            logger.info("Step 1/3: fetch")
            fetch_results = fetch_all(config, fail_fast=fail_fast)
            logger.info("Fetched %s scheme page(s)", len(fetch_results))

        if args.skip_extract:
            logger.info("Skipping extract (--skip-extract)")
        else:
            logger.info("Step 2/3: extract")
            records = extract_all(config, fail_fast=fail_fast, write=True)
            logger.info("Extracted %s processed record(s)", len(records))

        logger.info("Step 3/3: chunk + embed + build index")
        manifest = build_index(config, write_jsonl=not args.no_jsonl)

        summary = {
            "status": "ok",
            "scheme_count": manifest["scheme_count"],
            "chunk_count": manifest["chunk_count"],
            "expected_chunk_count": manifest["expected_chunk_count"],
            "vector_store": manifest.get("vector_store"),
            "index_dir": manifest.get("index_dir"),
            "built_at": manifest.get("built_at"),
        }
        print(json.dumps(summary, indent=2))
        logger.info(
            "Rebuild complete: %s chunks for %s schemes",
            summary["chunk_count"],
            summary["scheme_count"],
        )
        return 0
    except Exception as exc:  # noqa: BLE001 — CLI boundary
        logger.exception("Rebuild failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
