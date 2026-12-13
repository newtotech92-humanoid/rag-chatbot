"""Fetch allowlisted mutual-fund scheme pages into data/raw/."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src.config import load_config

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 45.0
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (compatible; MF-FAQ-Assistant/0.1; +https://localhost; research)"
)


class FetchError(Exception):
    """Raised when a corpus URL cannot be fetched or saved."""


@dataclass
class FetchResult:
    scheme_id: str
    scheme_name: str
    url: str
    html_path: str
    meta_path: str
    fetched_at: str
    status_code: int
    content_length: int


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _raw_paths(raw_dir: Path, scheme_id: str) -> tuple[Path, Path]:
    html_path = raw_dir / f"{scheme_id}.html"
    meta_path = raw_dir / f"{scheme_id}.meta.json"
    return html_path, meta_path


def _write_meta(meta_path: Path, payload: dict[str, Any]) -> None:
    meta_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def fetch_scheme(
    scheme: dict[str, Any],
    raw_dir: str | Path,
    *,
    client: httpx.Client | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> FetchResult:
    """
    Download one allowlisted scheme page and persist HTML + fetch metadata.

    Raises FetchError on HTTP/network/empty-body failures (never silent skip).
    """
    scheme_id = scheme["scheme_id"]
    scheme_name = scheme.get("scheme_name", scheme_id)
    url = scheme["url"]
    raw_path = Path(raw_dir)
    raw_path.mkdir(parents=True, exist_ok=True)
    html_path, meta_path = _raw_paths(raw_path, scheme_id)

    owns_client = client is None
    http = client or httpx.Client(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": DEFAULT_USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
    )

    fetched_at = _utc_now_iso()
    logger.info("Fetching %s (%s)", scheme_id, url)

    try:
        try:
            response = http.get(url)
        except httpx.RequestError as exc:
            raise FetchError(f"Network error fetching {scheme_id} from {url}: {exc}") from exc

        status = response.status_code
        if status >= 400:
            raise FetchError(
                f"HTTP {status} fetching {scheme_id} from {url}"
            )

        html = response.text
        if not html or not html.strip():
            raise FetchError(f"Empty HTML body for {scheme_id} from {url}")

        html_path.write_text(html, encoding="utf-8")
        content_length = len(html.encode("utf-8"))

        meta = {
            "scheme_id": scheme_id,
            "scheme_name": scheme_name,
            "url": url,
            "fetched_at": fetched_at,
            "status_code": status,
            "content_length": content_length,
            "content_type": response.headers.get("content-type"),
            "final_url": str(response.url),
            "html_file": html_path.name,
        }
        _write_meta(meta_path, meta)

        result = FetchResult(
            scheme_id=scheme_id,
            scheme_name=scheme_name,
            url=url,
            html_path=str(html_path),
            meta_path=str(meta_path),
            fetched_at=fetched_at,
            status_code=status,
            content_length=content_length,
        )
        logger.info(
            "Saved %s (%s bytes) at %s",
            html_path.name,
            content_length,
            fetched_at,
        )
        return result
    finally:
        if owns_client:
            http.close()


def fetch_all(
    config: dict[str, Any] | None = None,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    fail_fast: bool = True,
) -> list[FetchResult]:
    """
    Fetch every corpus URL from config into data/raw/.

    By default fail_fast=True: first error aborts and raises FetchError.
    If fail_fast=False, attempts all schemes and raises a single FetchError
    summarizing failures (successful schemes are still saved).
    """
    cfg = config or load_config()
    raw_dir = Path(cfg["paths"]["raw_dir"])
    corpus = cfg["corpus"]

    results: list[FetchResult] = []
    errors: list[str] = []

    with httpx.Client(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": DEFAULT_USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
    ) as client:
        for scheme in corpus:
            try:
                results.append(fetch_scheme(scheme, raw_dir, client=client, timeout=timeout))
            except FetchError as exc:
                logger.error("%s", exc)
                if fail_fast:
                    raise
                errors.append(str(exc))

    if errors:
        joined = "; ".join(errors)
        raise FetchError(
            f"Failed to fetch {len(errors)}/{len(corpus)} scheme(s): {joined}"
        )

    # Write a batch manifest for downstream phases
    manifest_path = raw_dir / "fetch_manifest.json"
    manifest = {
        "fetched_at": _utc_now_iso(),
        "scheme_count": len(results),
        "schemes": [asdict(r) for r in results],
    }
    _write_meta(manifest_path, manifest)
    logger.info("Wrote fetch manifest: %s", manifest_path)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch allowlisted scheme HTML into data/raw/")
    parser.add_argument(
        "--scheme-id",
        help="Fetch a single scheme_id instead of the full corpus",
    )
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help="Attempt all schemes even if some fail (still exits non-zero on failures)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"HTTP timeout in seconds (default: {DEFAULT_TIMEOUT_SECONDS})",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable debug logging",
    )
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
            result = fetch_scheme(scheme, config["paths"]["raw_dir"], timeout=args.timeout)
            print(json.dumps(asdict(result), indent=2))
            return 0

        results = fetch_all(
            config,
            timeout=args.timeout,
            fail_fast=not args.continue_on_error,
        )
        print(json.dumps([asdict(r) for r in results], indent=2))
        return 0
    except FetchError as exc:
        logger.error("Fetch failed: %s", exc)
        return 1
    except Exception as exc:  # noqa: BLE001 — CLI boundary
        logger.exception("Unexpected error: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
