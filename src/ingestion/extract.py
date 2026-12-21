"""Extract structured scheme facts from fetched Groww HTML into data/processed/."""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from src.config import load_config

logger = logging.getLogger(__name__)

NEXT_DATA_RE = re.compile(
    r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',
    re.DOTALL,
)

ATTRIBUTE_KEYS = (
    "expense_ratio",
    "exit_load",
    "min_sip",
    "lock_in",
    "riskometer",
    "benchmark",
    "category",
    "nav",
    "aum",
)

DEFAULT_PROCESS_NOTES = {
    "download_statements": (
        "Capital gains and account statements are typically downloaded from your "
        "registrar (CAMS/KFintech) or the AMC investor portal after login. "
        "This assistant does not access accounts and never asks for PAN, Aadhaar, "
        "OTPs, or passwords."
    ),
}


class ExtractError(Exception):
    """Raised when a scheme cannot be extracted into a fact record."""


def _utc_date() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ExtractError(f"Invalid JSON in {path}: {exc}") from exc
    return data if isinstance(data, dict) else None


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _parse_next_data(html: str) -> dict[str, Any] | None:
    match = NEXT_DATA_RE.search(html)
    if not match:
        return None
    try:
        payload = json.loads(match.group(1))
    except json.JSONDecodeError:
        logger.warning("Failed to parse __NEXT_DATA__ JSON")
        return None
    page_props = (
        payload.get("props", {}).get("pageProps", {})
        if isinstance(payload, dict)
        else {}
    )
    mf = page_props.get("mfServerSideData")
    return mf if isinstance(mf, dict) else None


def _fmt_percent(value: Any) -> str | None:
    if value is None or value == "":
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return str(value)
    text = f"{num:.2f}".rstrip("0").rstrip(".")
    return f"{text}%"


def _fmt_rupees(value: Any) -> str | None:
    if value is None or value == "":
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return str(value)
    if num.is_integer():
        return f"₹{int(num)}"
    return f"₹{num:,.2f}"


def _fmt_aum_cr(value: Any) -> str | None:
    if value is None or value == "":
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return str(value)
    text = f"{num:,.2f}".rstrip("0").rstrip(".")
    return f"₹{text} Cr"


def _fmt_lock_in(lock_in: Any) -> str | None:
    if lock_in is None:
        return None
    if isinstance(lock_in, str):
        return lock_in.strip() or None
    if not isinstance(lock_in, dict):
        return str(lock_in)

    years = lock_in.get("years")
    months = lock_in.get("months")
    days = lock_in.get("days")
    if years is None and months is None and days is None:
        return "No lock-in period"

    parts: list[str] = []
    if years:
        parts.append(f"{years} year" + ("s" if years != 1 else ""))
    if months:
        parts.append(f"{months} month" + ("s" if months != 1 else ""))
    if days:
        parts.append(f"{days} day" + ("s" if days != 1 else ""))
    return ", ".join(parts) if parts else "No lock-in period"


def _riskometer_from_mf(mf: dict[str, Any]) -> str | None:
    return_stats = mf.get("return_stats")
    if isinstance(return_stats, list) and return_stats:
        risk = return_stats[0].get("risk")
        if risk:
            return str(risk)
    nfo_risk = mf.get("nfo_risk")
    if nfo_risk:
        return str(nfo_risk).replace(" Riskometer", "").strip()
    return None


def _category_from_mf(mf: dict[str, Any]) -> str | None:
    category = mf.get("category")
    sub = mf.get("sub_category")
    if category and sub:
        return f"{category} - {sub}"
    return category or sub or None


def _nav_from_mf(mf: dict[str, Any]) -> str | None:
    nav = mf.get("nav")
    if nav is None:
        return None
    try:
        nav_text = f"₹{float(nav):,.4f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        nav_text = str(nav)
    nav_date = mf.get("nav_date")
    if nav_date:
        return f"{nav_text} (as of {nav_date})"
    return nav_text


def _factsheet_url(mf: dict[str, Any]) -> str | None:
    for key in ("brochure_link", "scheme_info_link"):
        value = mf.get(key)
        if isinstance(value, str) and value.strip().startswith("http"):
            return value.strip()
    return None


def _attributes_from_mf(mf: dict[str, Any]) -> dict[str, Any]:
    # Groww's UI displays base_expense_ratio (e.g. 0.59% vs total 0.73% with levies).
    raw_er = mf.get("base_expense_ratio")
    if raw_er in (None, ""):
        raw_er = mf.get("expense_ratio")
    return {
        "expense_ratio": _fmt_percent(raw_er),
        "exit_load": (str(mf["exit_load"]).strip() if mf.get("exit_load") else None),
        "min_sip": _fmt_rupees(mf.get("min_sip_investment")),
        "lock_in": _fmt_lock_in(mf.get("lock_in")),
        "riskometer": _riskometer_from_mf(mf),
        "benchmark": mf.get("benchmark_name") or mf.get("benchmark"),
        "category": _category_from_mf(mf),
        "nav": _nav_from_mf(mf),
        "aum": _fmt_aum_cr(mf.get("aum")),
    }


def _soup_label_value(soup: BeautifulSoup, labels: tuple[str, ...]) -> str | None:
    """Best-effort HTML fallback: find a label and nearby value text."""
    for label in labels:
        node = soup.find(string=re.compile(rf"^\s*{re.escape(label)}\s*$", re.I))
        if node is None:
            continue
        parent = node.parent
        if parent is None:
            continue
        # common Groww pattern: label in one div, value in sibling
        container = parent.parent
        if container is not None:
            texts = [t.strip() for t in container.stripped_strings if t.strip()]
            if len(texts) >= 2:
                for i, t in enumerate(texts):
                    if t.lower() == label.lower() and i + 1 < len(texts):
                        return texts[i + 1]
        sibling = parent.find_next(string=True)
        if sibling and sibling.strip() and sibling.strip().lower() != label.lower():
            return sibling.strip()
    return None


def _attributes_from_html(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "lxml")
    attrs = {key: None for key in ATTRIBUTE_KEYS}

    attrs["expense_ratio"] = _soup_label_value(soup, ("Expense ratio", "Expense Ratio"))
    attrs["exit_load"] = _soup_label_value(soup, ("Exit Load", "Exit load"))
    attrs["min_sip"] = _soup_label_value(
        soup, ("Min SIP amount", "Minimum SIP", "Min. SIP", "SIP")
    )
    attrs["riskometer"] = _soup_label_value(soup, ("Risk", "Riskometer"))
    attrs["benchmark"] = _soup_label_value(soup, ("Benchmark",))
    attrs["aum"] = _soup_label_value(soup, ("AUM", "Fund size", "Fund Size"))
    attrs["nav"] = _soup_label_value(soup, ("NAV",))
    attrs["category"] = _soup_label_value(soup, ("Category",))
    attrs["lock_in"] = _soup_label_value(soup, ("Lock-in", "Lock in", "Lock-in Period"))

    # Normalize obvious raw number leftovers if present
    if attrs["expense_ratio"] and not str(attrs["expense_ratio"]).endswith("%"):
        maybe = _fmt_percent(str(attrs["expense_ratio"]).replace("%", "").strip())
        if maybe:
            attrs["expense_ratio"] = maybe
    return attrs


def _merge_attributes(*sources: dict[str, Any]) -> dict[str, Any]:
    merged = {key: None for key in ATTRIBUTE_KEYS}
    for source in sources:
        for key in ATTRIBUTE_KEYS:
            value = source.get(key)
            if value is not None and value != "":
                merged[key] = value
    return merged


def _last_updated(meta: dict[str, Any] | None, mf: dict[str, Any] | None) -> str:
    if meta and meta.get("fetched_at"):
        # Prefer calendar date from fetch timestamp
        fetched = str(meta["fetched_at"])
        return fetched[:10]
    if mf and mf.get("nav_date"):
        # Groww uses e.g. 11-Dec-2026
        raw = str(mf["nav_date"])
        for fmt in ("%d-%b-%Y", "%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(raw, fmt).date().isoformat()
            except ValueError:
                continue
        return raw
    return _utc_date()


def _core_attribute_count(attributes: dict[str, Any]) -> int:
    core = ("expense_ratio", "exit_load", "min_sip", "riskometer", "benchmark")
    return sum(1 for key in core if attributes.get(key))


def build_fact_record(
    scheme: dict[str, Any],
    *,
    amc: str,
    html: str,
    meta: dict[str, Any] | None = None,
    manual_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build a structured fact record for one scheme.

    Extraction order:
    1. Groww ``__NEXT_DATA__`` / ``mfServerSideData`` (preferred)
    2. HTML label heuristics (fallback)
    3. Optional hand-curated ``*.manual.json`` override (non-null fields win)
    """
    mf = _parse_next_data(html)
    from_mf = _attributes_from_mf(mf) if mf else {key: None for key in ATTRIBUTE_KEYS}
    from_html = _attributes_from_html(html)
    # Later sources win: HTML fills gaps, __NEXT_DATA__ preferred when present.
    attributes = _merge_attributes(from_html, from_mf)

    scheme_name = (
        (mf or {}).get("scheme_name")
        or scheme.get("scheme_name")
        or scheme["scheme_id"]
    )
    source_url = scheme["url"]
    factsheet_url = _factsheet_url(mf) if mf else None
    last_updated = _last_updated(meta, mf)

    record: dict[str, Any] = {
        "scheme_id": scheme["scheme_id"],
        "scheme_name": scheme_name,
        "amc": amc,
        "source_url": source_url,
        "factsheet_url": factsheet_url,
        "last_updated_from_sources": last_updated,
        "attributes": attributes,
        "process_notes": dict(DEFAULT_PROCESS_NOTES),
        "extraction": {
            "method": "next_data" if mf else "html_fallback",
            "fetched_at": (meta or {}).get("fetched_at"),
            "core_fields_found": _core_attribute_count(attributes),
        },
    }

    if manual_override:
        record = _apply_manual_override(record, manual_override)
        record["extraction"]["manual_override_applied"] = True

    if _core_attribute_count(record["attributes"]) == 0:
        raise ExtractError(
            f"No core attributes extracted for {scheme['scheme_id']}. "
            "Selectors may need updating, or seed data/processed/"
            f"{scheme['scheme_id']}.manual.json"
        )

    return record


def _apply_manual_override(
    record: dict[str, Any], override: dict[str, Any]
) -> dict[str, Any]:
    """Merge hand-curated fields; non-null override values win."""
    merged = dict(record)
    for key in (
        "scheme_name",
        "amc",
        "source_url",
        "factsheet_url",
        "last_updated_from_sources",
    ):
        if override.get(key) not in (None, ""):
            merged[key] = override[key]

    attrs = dict(merged.get("attributes") or {})
    override_attrs = override.get("attributes") or {}
    if isinstance(override_attrs, dict):
        for key in ATTRIBUTE_KEYS:
            if override_attrs.get(key) not in (None, ""):
                attrs[key] = override_attrs[key]
    merged["attributes"] = attrs

    process_notes = dict(merged.get("process_notes") or {})
    override_notes = override.get("process_notes") or {}
    if isinstance(override_notes, dict):
        for key, value in override_notes.items():
            if value not in (None, ""):
                process_notes[key] = value
    merged["process_notes"] = process_notes
    return merged


def extract_scheme(
    scheme: dict[str, Any],
    *,
    amc: str,
    raw_dir: str | Path,
    processed_dir: str | Path,
    write: bool = True,
) -> dict[str, Any]:
    """Extract one scheme from raw HTML and optionally write processed JSON."""
    scheme_id = scheme["scheme_id"]
    raw_path = Path(raw_dir)
    html_path = raw_path / f"{scheme_id}.html"
    meta_path = raw_path / f"{scheme_id}.meta.json"
    processed_path = Path(processed_dir) / f"{scheme_id}.json"
    manual_path = Path(processed_dir) / f"{scheme_id}.manual.json"

    if not html_path.is_file():
        raise ExtractError(
            f"Missing raw HTML for {scheme_id}: {html_path}. Run fetch first."
        )

    html = html_path.read_text(encoding="utf-8")
    meta = _read_json(meta_path)
    manual = _read_json(manual_path)

    record = build_fact_record(
        scheme,
        amc=amc,
        html=html,
        meta=meta,
        manual_override=manual,
    )

    if write:
        _write_json(processed_path, record)
        logger.info(
            "Wrote %s (%s core fields, method=%s)",
            processed_path.name,
            record["extraction"]["core_fields_found"],
            record["extraction"]["method"],
        )
    return record


def extract_all(
    config: dict[str, Any] | None = None,
    *,
    fail_fast: bool = True,
    write: bool = True,
) -> list[dict[str, Any]]:
    """Extract every corpus scheme into data/processed/."""
    cfg = config or load_config()
    raw_dir = Path(cfg["paths"]["raw_dir"])
    processed_dir = Path(cfg["paths"]["processed_dir"])
    amc = cfg["amc"]

    records: list[dict[str, Any]] = []
    errors: list[str] = []

    for scheme in cfg["corpus"]:
        try:
            records.append(
                extract_scheme(
                    scheme,
                    amc=amc,
                    raw_dir=raw_dir,
                    processed_dir=processed_dir,
                    write=write,
                )
            )
        except ExtractError as exc:
            logger.error("%s", exc)
            if fail_fast:
                raise
            errors.append(str(exc))

    if errors:
        raise ExtractError(
            f"Failed to extract {len(errors)}/{len(cfg['corpus'])} scheme(s): "
            + "; ".join(errors)
        )
    return records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract structured facts from data/raw into data/processed"
    )
    parser.add_argument("--scheme-id", help="Extract a single scheme_id only")
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help="Continue extracting remaining schemes after a failure",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print records without writing processed JSON files",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    try:
        config = load_config()
        if args.scheme_id:
            scheme = next(
                (s for s in config["corpus"] if s["scheme_id"] == args.scheme_id),
                None,
            )
            if scheme is None:
                allowed = ", ".join(s["scheme_id"] for s in config["corpus"])
                logger.error("Unknown scheme_id %r. Allowed: %s", args.scheme_id, allowed)
                return 1
            record = extract_scheme(
                scheme,
                amc=config["amc"],
                raw_dir=config["paths"]["raw_dir"],
                processed_dir=config["paths"]["processed_dir"],
                write=not args.dry_run,
            )
            print(json.dumps(record, indent=2, ensure_ascii=False))
            return 0

        records = extract_all(
            config,
            fail_fast=not args.continue_on_error,
            write=not args.dry_run,
        )
        summary = [
            {
                "scheme_id": r["scheme_id"],
                "core_fields_found": r["extraction"]["core_fields_found"],
                "method": r["extraction"]["method"],
                "expense_ratio": r["attributes"].get("expense_ratio"),
                "exit_load": r["attributes"].get("exit_load"),
                "riskometer": r["attributes"].get("riskometer"),
            }
            for r in records
        ]
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0
    except ExtractError as exc:
        logger.error("Extract failed: %s", exc)
        return 1
    except Exception as exc:  # noqa: BLE001 — CLI boundary
        logger.exception("Unexpected error: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
