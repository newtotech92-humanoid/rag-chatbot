"""Resolve a user question to a corpus scheme_id via name/alias matching."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


def normalize_text(text: str) -> str:
    """Lowercase and collapse non-alphanumerics to single spaces."""
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


@dataclass(frozen=True)
class _AliasEntry:
    alias_norm: str
    scheme_id: str
    length: int


def _build_alias_entries(config: dict[str, Any]) -> list[_AliasEntry]:
    entries: list[_AliasEntry] = []
    seen: set[tuple[str, str]] = set()

    for scheme in config.get("corpus", []):
        scheme_id = scheme["scheme_id"]
        candidates = [
            scheme_id.replace("-", " "),
            scheme.get("scheme_name", ""),
            *scheme.get("aliases", []),
        ]
        for raw in candidates:
            if not raw:
                continue
            alias_norm = normalize_text(str(raw))
            if not alias_norm:
                continue
            key = (alias_norm, scheme_id)
            if key in seen:
                continue
            seen.add(key)
            entries.append(
                _AliasEntry(
                    alias_norm=alias_norm,
                    scheme_id=scheme_id,
                    length=len(alias_norm),
                )
            )

    # Longest first so "hdfc mid cap" wins over "mid cap" when both match
    entries.sort(key=lambda e: (-e.length, e.alias_norm))
    return entries


def resolve_scheme_id(question: str, config: dict[str, Any]) -> str | None:
    """
    Map question text to a single scheme_id.

    Returns None when no alias matches or when two different schemes match
    with the same longest alias length (ambiguous).
    """
    query = normalize_text(question)
    if not query:
        return None

    # Pad with spaces so short tokens like "sip" don't false-positive inside words
    padded = f" {query} "
    matches: list[_AliasEntry] = []
    for entry in _build_alias_entries(config):
        needle = f" {entry.alias_norm} "
        if needle in padded:
            matches.append(entry)

    if not matches:
        return None

    # Best alias length per scheme among hits
    best_by_scheme: dict[str, _AliasEntry] = {}
    for entry in matches:
        current = best_by_scheme.get(entry.scheme_id)
        if current is None or entry.length > current.length:
            best_by_scheme[entry.scheme_id] = entry

    if len(best_by_scheme) == 1:
        return next(iter(best_by_scheme.keys()))

    ranked = sorted(best_by_scheme.values(), key=lambda e: -e.length)
    # Unique longest alias wins; equal-length hits across schemes → ambiguous
    if ranked[0].length > ranked[1].length:
        return ranked[0].scheme_id
    return None
