"""Field-aware, scheme-grounded chunking over data/processed/*.json."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from src.config import load_config

logger = logging.getLogger(__name__)

CORPUS_SHARED_SCHEME_ID = "corpus-shared"
CORPUS_SHARED_SCHEME_NAME = "All listed HDFC schemes"

ATTRIBUTE_LABELS: dict[str, str] = {
    "expense_ratio": "Expense ratio",
    "exit_load": "Exit load",
    "min_sip": "Minimum SIP amount",
    "lock_in": "Lock-in period",
    "riskometer": "Riskometer / risk level",
    "benchmark": "Benchmark index",
    "category": "Scheme category",
    "nav": "Latest NAV",
    "aum": "AUM / fund size",
}

ATTRIBUTE_ORDER = tuple(ATTRIBUTE_LABELS.keys())


class ChunkError(Exception):
    """Raised when processed records cannot be turned into chunks."""


def _is_present(value: Any) -> bool:
    return value is not None and str(value).strip() != ""


def _normalize_exit_load(value: str) -> str:
    return value.strip().rstrip(".")


def _base_metadata(record: dict[str, Any], *, attr: str, chunk_id: str) -> dict[str, str]:
    factsheet = record.get("factsheet_url")
    return {
        "chunk_id": chunk_id,
        "scheme_id": record["scheme_id"],
        "scheme_name": record["scheme_name"],
        "attr": attr,
        "source_url": record["source_url"],
        "last_updated_from_sources": record["last_updated_from_sources"],
        "factsheet_url": factsheet if _is_present(factsheet) else "",
        "amc": record["amc"],
    }


def _attribute_chunk(record: dict[str, Any], attr: str, value: str) -> dict[str, Any]:
    if attr == "exit_load":
        value = _normalize_exit_load(value)

    label = ATTRIBUTE_LABELS[attr]
    scheme_name = record["scheme_name"]
    amc = record["amc"]
    source_url = record["source_url"]
    text = (
        f"{scheme_name} ({amc}). {label}: {value}. "
        f"Source page: {source_url}."
    )
    chunk_id = f"{record['scheme_id']}__{attr}"
    return {
        "id": chunk_id,
        "text": text,
        "metadata": _base_metadata(record, attr=attr, chunk_id=chunk_id),
    }


def _overview_chunk(record: dict[str, Any]) -> dict[str, Any] | None:
    attrs = record.get("attributes") or {}
    required = ("category", "expense_ratio", "min_sip", "riskometer", "benchmark")
    if not all(_is_present(attrs.get(key)) for key in required):
        logger.warning(
            "Skipping overview for %s — missing snapshot fields",
            record.get("scheme_id"),
        )
        return None

    scheme_name = record["scheme_name"]
    amc = record["amc"]
    text = (
        f"{scheme_name} is an {attrs['category']} scheme from {amc}. "
        f"Key facts snapshot: expense ratio {attrs['expense_ratio']}; "
        f"minimum SIP {attrs['min_sip']}; riskometer {attrs['riskometer']}; "
        f"benchmark {attrs['benchmark']}."
    )
    chunk_id = f"{record['scheme_id']}__overview"
    return {
        "id": chunk_id,
        "text": text,
        "metadata": _base_metadata(record, attr="overview", chunk_id=chunk_id),
    }


def _process_chunk(
    sample_record: dict[str, Any],
    *,
    educational_url: str,
) -> dict[str, Any]:
    notes = (sample_record.get("process_notes") or {}).get("download_statements")
    if not _is_present(notes):
        raise ChunkError(
            "Missing process_notes.download_statements on processed records"
        )

    last_updated = sample_record["last_updated_from_sources"]
    amc = sample_record["amc"]
    text = (
        f"{notes} This process guidance applies to all listed {amc} schemes "
        f"in this assistant. For investor education see: {educational_url}."
    )
    chunk_id = f"{CORPUS_SHARED_SCHEME_ID}__process"
    return {
        "id": chunk_id,
        "text": text,
        "metadata": {
            "chunk_id": chunk_id,
            "scheme_id": CORPUS_SHARED_SCHEME_ID,
            "scheme_name": CORPUS_SHARED_SCHEME_NAME,
            "attr": "process",
            "source_url": educational_url,
            "last_updated_from_sources": last_updated,
            "factsheet_url": "",
            "amc": amc,
        },
    }


def chunk_record(record: dict[str, Any]) -> list[dict[str, Any]]:
    """Emit attribute + overview chunks for one processed scheme record."""
    if "scheme_id" not in record or "scheme_name" not in record:
        raise ChunkError("Processed record missing scheme_id/scheme_name")

    chunks: list[dict[str, Any]] = []
    attrs = record.get("attributes") or {}
    for attr in ATTRIBUTE_ORDER:
        value = attrs.get(attr)
        if _is_present(value):
            chunks.append(_attribute_chunk(record, attr, str(value)))

    overview = _overview_chunk(record)
    if overview is not None:
        chunks.append(overview)
    return chunks


def load_processed_records(processed_dir: str | Path) -> list[dict[str, Any]]:
    path = Path(processed_dir)
    files = sorted(p for p in path.glob("*.json") if not p.name.endswith(".manual.json"))
    # Exclude chunk export artifacts if present
    files = [p for p in files if p.name not in {"chunks.json", "chunk_manifest.json"}]
    records: list[dict[str, Any]] = []
    for file_path in files:
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ChunkError(f"Invalid JSON in {file_path}: {exc}") from exc
        if not isinstance(data, dict) or "scheme_id" not in data:
            logger.warning("Skipping non-scheme JSON: %s", file_path.name)
            continue
        records.append(data)
    if not records:
        raise ChunkError(f"No processed scheme JSON found in {path}")
    return records


def chunk_records(
    processed_dir: str | Path,
    *,
    educational_url: str | None = None,
    config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Build the full chunk inventory for the processed corpus.

    Returns ~51 chunks for the current 5-scheme dataset:
    5 × (9 attributes + 1 overview) + 1 shared process chunk.
    """
    cfg = config or load_config()
    edu_url = educational_url or cfg["refusal"]["educational_url"]
    records = load_processed_records(processed_dir)

    chunks: list[dict[str, Any]] = []
    for record in records:
        chunks.extend(chunk_record(record))

    # Shared process note once (identical across schemes today)
    chunks.append(_process_chunk(records[0], educational_url=edu_url))

    # Deterministic order for stable rebuilds
    chunks.sort(key=lambda c: c["id"])

    process_count = sum(1 for c in chunks if c["metadata"]["attr"] == "process")
    if process_count != 1:
        raise ChunkError(f"Expected exactly 1 process chunk, found {process_count}")

    logger.info(
        "Built %s chunks from %s schemes (process=%s)",
        len(chunks),
        len(records),
        process_count,
    )
    return chunks


def write_chunks_jsonl(chunks: list[dict[str, Any]], output_path: str | Path) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Chunk processed scheme JSON into retrieval units"
    )
    parser.add_argument(
        "--write-jsonl",
        action="store_true",
        help="Write data/processed/chunks.jsonl for inspection",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    try:
        config = load_config()
        chunks = chunk_records(config["paths"]["processed_dir"], config=config)
        summary = {
            "chunk_count": len(chunks),
            "by_attr": {},
            "scheme_ids": sorted(
                {c["metadata"]["scheme_id"] for c in chunks}
            ),
        }
        for chunk in chunks:
            attr = chunk["metadata"]["attr"]
            summary["by_attr"][attr] = summary["by_attr"].get(attr, 0) + 1

        if args.write_jsonl:
            out = Path(config["paths"]["processed_dir"]) / "chunks.jsonl"
            write_chunks_jsonl(chunks, out)
            summary["jsonl"] = str(out)
            logger.info("Wrote %s", out)

        print(json.dumps(summary, indent=2))
        return 0
    except ChunkError as exc:
        logger.error("Chunk failed: %s", exc)
        return 1
    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected error: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
