"""Embed chunks and persist a FAISS vector index under data/index/."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import faiss
import numpy as np

from src.config import load_config
from src.ingestion.chunk import chunk_records, write_chunks_jsonl
from src.retrieval.embedder import Embedder

logger = logging.getLogger(__name__)

FAISS_INDEX_FILE = "faiss.index"
CHUNKS_META_FILE = "chunks_meta.json"
MANIFEST_FILE = "index_manifest.json"


class BuildIndexError(Exception):
    """Raised when the vector index cannot be built."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def build_index(
    config: dict[str, Any] | None = None,
    *,
    write_jsonl: bool = True,
    embedder: Embedder | None = None,
) -> dict[str, Any]:
    """
    Chunk processed JSON, embed texts, and persist a FAISS index.

    Writes:
    - ``data/index/faiss.index``
    - ``data/index/chunks_meta.json`` (ids/texts/metadatas aligned to vectors)
    - ``data/index/index_manifest.json``
    """
    cfg = config or load_config()
    processed_dir = Path(cfg["paths"]["processed_dir"])
    index_dir = Path(cfg["paths"]["index_dir"])
    index_dir.mkdir(parents=True, exist_ok=True)

    chunks = chunk_records(processed_dir, config=cfg)
    if not chunks:
        raise BuildIndexError("No chunks produced — cannot build index")

    if write_jsonl:
        jsonl_path = processed_dir / "chunks.jsonl"
        write_chunks_jsonl(chunks, jsonl_path)
        logger.info("Wrote inspection export: %s", jsonl_path)

    model = embedder or Embedder(cfg["env"]["embedding_model"])
    texts = [c["text"] for c in chunks]
    ids = [c["id"] for c in chunks]
    metadatas = [c["metadata"] for c in chunks]

    logger.info("Embedding %s chunks with %s", len(texts), model.model_name)
    embeddings = model.embed_documents(texts)
    if len(embeddings) != len(texts):
        raise BuildIndexError("Embedding count mismatch")

    matrix = np.asarray(embeddings, dtype=np.float32)
    if matrix.ndim != 2:
        raise BuildIndexError("Embeddings must be a 2D matrix")
    # Embedder already L2-normalizes; IndexFlatIP ≈ cosine similarity
    faiss.normalize_L2(matrix)
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)

    faiss_path = index_dir / FAISS_INDEX_FILE
    faiss.write_index(index, str(faiss_path))

    chunks_meta = {
        "ids": ids,
        "documents": texts,
        "metadatas": metadatas,
    }
    meta_path = index_dir / CHUNKS_META_FILE
    meta_path.write_text(
        json.dumps(chunks_meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    scheme_ids = sorted(
        {
            m["scheme_id"]
            for m in metadatas
            if m["scheme_id"] != "corpus-shared"
        }
    )
    by_attr: dict[str, int] = {}
    for meta in metadatas:
        by_attr[meta["attr"]] = by_attr.get(meta["attr"], 0) + 1

    expected_chunks = len(scheme_ids) * (9 + 1) + 1  # attrs + overview + process
    manifest = {
        "built_at": _utc_now_iso(),
        "vector_store": "faiss",
        "faiss_index_file": FAISS_INDEX_FILE,
        "chunks_meta_file": CHUNKS_META_FILE,
        "amc": cfg["amc"],
        "embedding_model": model.model_name,
        "embedding_dimension": int(matrix.shape[1]),
        "scheme_ids": scheme_ids,
        "scheme_count": len(scheme_ids),
        "chunk_count": len(chunks),
        "expected_chunk_count": expected_chunks,
        "by_attr": by_attr,
        "notes": [
            "Using FAISS IndexFlatIP on L2-normalized embeddings (cosine).",
            "Chroma was skipped on this environment because chroma-hnswlib "
            "requires Microsoft C++ Build Tools; FAISS is an approved alternative.",
            "Retrieval must support scheme_id metadata filtering because "
            "min_sip, riskometer, and lock_in values collide across schemes.",
            "Chunk texts are scheme-grounded; do not embed bare attribute values.",
            "Exactly one corpus-shared process chunk is included.",
        ],
        "index_dir": str(index_dir),
    }

    manifest_path = index_dir / MANIFEST_FILE
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    logger.info(
        "Index ready: %s chunks (expected ~%s) → %s",
        manifest["chunk_count"],
        expected_chunks,
        manifest_path,
    )
    return manifest


def load_index(index_dir: str | Path) -> tuple[Any, dict[str, Any]]:
    """
    Load FAISS index + chunk metadata for retrieval (Phase 2).

    Returns ``(faiss_index, chunks_meta)`` where chunks_meta has
    ``ids``, ``documents``, ``metadatas`` lists aligned to vector rows.
    """
    root = Path(index_dir)
    faiss_path = root / FAISS_INDEX_FILE
    meta_path = root / CHUNKS_META_FILE
    if not faiss_path.is_file() or not meta_path.is_file():
        raise BuildIndexError(
            f"Missing index files under {root}. Run build_index first."
        )
    index = faiss.read_index(str(faiss_path))
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    return index, meta


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build FAISS index from processed scheme JSON"
    )
    parser.add_argument(
        "--no-jsonl",
        action="store_true",
        help="Skip writing data/processed/chunks.jsonl",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    try:
        manifest = build_index(write_jsonl=not args.no_jsonl)
        print(json.dumps(manifest, indent=2))
        return 0
    except BuildIndexError as exc:
        logger.error("Build index failed: %s", exc)
        return 1
    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected error: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
