#!/usr/bin/env python3
"""
Smoke-check that stored embeddings retrieve the right fund facts.

Shows a few sample vectors, then runs probe questions against the FAISS
index and reports whether the expected chunk lands in the top matches.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

import faiss
import numpy as np

# Allow running as: py -3 scripts/verify_embeddings.py
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import load_config
from src.ingestion.build_index import load_index
from src.retrieval.embedder import Embedder

logger = logging.getLogger("verify_embeddings")

# (question, expected_chunk_id) — expected chunk should appear in top_k
PROBE_QUESTIONS: list[tuple[str, str]] = [
    (
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        "hdfc-large-cap-fund-direct-growth__expense_ratio",
    ),
    (
        "What is the exit load for HDFC Small Cap Fund Direct Growth?",
        "hdfc-small-cap-fund-direct-growth__exit_load",
    ),
    (
        "What is the riskometer of HDFC Multi Cap Fund Direct Growth?",
        "hdfc-multi-cap-fund-direct-growth__riskometer",
    ),
    (
        "What is the minimum SIP for HDFC Mid Cap Fund?",
        "hdfc-mid-cap-fund-direct-growth__min_sip",
    ),
    (
        "What is the NAV of HDFC Silver ETF FoF Direct Growth?",
        "hdfc-silver-etf-fof-direct-growth__nav",
    ),
    (
        "What is the benchmark of HDFC Large Cap Fund?",
        "hdfc-large-cap-fund-direct-growth__benchmark",
    ),
    (
        "How do I download capital gains statements?",
        "corpus-shared__process",
    ),
]


def _preview_vector(vector: list[float] | np.ndarray, n: int = 8) -> str:
    arr = np.asarray(vector, dtype=np.float32).ravel()
    head = ", ".join(f"{x:.4f}" for x in arr[:n])
    return f"[{head}, ...]  dim={arr.size}  L2={float(np.linalg.norm(arr)):.4f}"


def _show_sample_embeddings(
    index: Any,
    meta: dict[str, Any],
    sample_ids: list[str],
) -> None:
    print("=" * 72)
    print("SAMPLE EMBEDDINGS (from FAISS index)")
    print("=" * 72)

    id_to_row = {chunk_id: i for i, chunk_id in enumerate(meta["ids"])}
    for chunk_id in sample_ids:
        row = id_to_row.get(chunk_id)
        if row is None:
            print(f"\n  MISSING: {chunk_id}")
            continue
        # Reconstruct vector from IndexFlatIP (exact index stores vectors)
        vector = index.reconstruct(row)
        text = meta["documents"][row]
        attr = meta["metadatas"][row].get("attr", "?")
        print(f"\n  id:    {chunk_id}")
        print(f"  attr:  {attr}")
        print(f"  text:  {text[:120]}{'...' if len(text) > 120 else ''}")
        print(f"  vec:   {_preview_vector(vector)}")


def _search(
    index: Any,
    meta: dict[str, Any],
    query_vec: list[float],
    top_k: int,
) -> list[dict[str, Any]]:
    q = np.asarray([query_vec], dtype=np.float32)
    faiss.normalize_L2(q)
    scores, rows = index.search(q, top_k)
    hits: list[dict[str, Any]] = []
    for score, row in zip(scores[0], rows[0], strict=True):
        if row < 0:
            continue
        hits.append(
            {
                "rank": len(hits) + 1,
                "score": float(score),
                "id": meta["ids"][row],
                "text": meta["documents"][row],
                "metadata": meta["metadatas"][row],
            }
        )
    return hits


def _run_probe_questions(
    index: Any,
    meta: dict[str, Any],
    embedder: Embedder,
    top_k: int,
    probes: list[tuple[str, str]],
) -> tuple[int, int]:
    print("\n" + "=" * 72)
    print(f"PROBE QUESTIONS (top_k={top_k}, cosine via IndexFlatIP)")
    print("=" * 72)

    passed = 0
    for question, expected_id in probes:
        query_vec = embedder.embed_query(question)
        hits = _search(index, meta, query_vec, top_k)
        hit_ids = [h["id"] for h in hits]
        ok = expected_id in hit_ids
        if ok:
            passed += 1
            rank = hit_ids.index(expected_id) + 1
            score = next(h["score"] for h in hits if h["id"] == expected_id)
            status = f"PASS  (rank #{rank}, score={score:.4f})"
        else:
            status = "FAIL  (expected chunk not in top_k)"

        print(f"\nQ: {question}")
        print(f"   expected: {expected_id}")
        print(f"   result:   {status}")
        print("   top matches:")
        for hit in hits:
            marker = " <-- expected" if hit["id"] == expected_id else ""
            snippet = hit["text"][:90].replace("\n", " ")
            print(
                f"     #{hit['rank']}  score={hit['score']:.4f}  "
                f"{hit['id']}{marker}"
            )
            print(f"         {snippet}...")

    return passed, len(probes)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify FAISS embeddings retrieve the expected fund chunks"
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=None,
        help="Matches to show per question (default: config retrieval.top_k)",
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=3,
        help="How many sample chunk embeddings to print (default: 3)",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    cfg = load_config()
    index_dir = Path(cfg["paths"]["index_dir"])
    top_k = args.top_k or int(cfg["retrieval"]["top_k"])

    manifest_path = index_dir / "index_manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        print("Index manifest")
        print(f"  model:     {manifest.get('embedding_model')}")
        print(f"  dim:       {manifest.get('embedding_dimension')}")
        print(f"  chunks:    {manifest.get('chunk_count')}")
        print(f"  built_at:  {manifest.get('built_at')}")
        print(f"  store:     {manifest.get('vector_store')}")
    else:
        print(f"No manifest at {manifest_path} (continuing anyway)")

    index, meta = load_index(index_dir)
    if index.ntotal != len(meta["ids"]):
        logger.error(
            "Index/meta mismatch: ntotal=%s ids=%s",
            index.ntotal,
            len(meta["ids"]),
        )
        return 1

    # Prefer diverse samples: expense ratio, NAV, process
    preferred = [
        "hdfc-large-cap-fund-direct-growth__expense_ratio",
        "hdfc-silver-etf-fof-direct-growth__nav",
        "corpus-shared__process",
    ]
    sample_ids = [cid for cid in preferred if cid in meta["ids"]]
    for cid in meta["ids"]:
        if len(sample_ids) >= args.samples:
            break
        if cid not in sample_ids:
            sample_ids.append(cid)

    _show_sample_embeddings(index, meta, sample_ids[: args.samples])

    # Also show a freshly computed query embedding for one example question
    embedder = Embedder(cfg["env"]["embedding_model"])
    demo_q = PROBE_QUESTIONS[0][0]
    demo_vec = embedder.embed_query(demo_q)
    print("\n" + "=" * 72)
    print("FRESH QUERY EMBEDDING")
    print("=" * 72)
    print(f"  question: {demo_q}")
    print(f"  vec:      {_preview_vector(demo_vec)}")

    passed, total = _run_probe_questions(
        index, meta, embedder, top_k, PROBE_QUESTIONS
    )

    print("\n" + "=" * 72)
    print(f"SUMMARY: {passed}/{total} probes hit expected chunk in top_{top_k}")
    print("=" * 72)
    if passed == total:
        print("Embeddings look healthy for these checks.")
        return 0

    print(
        "Some probes missed. Check chunk wording, scheme grounding, "
        "or raise top_k / rebuild the index."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
