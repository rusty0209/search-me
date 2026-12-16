"""Markdown loader: frontmatter plus a single heading-aware unit."""

from __future__ import annotations

from pathlib import Path

from ..errors import DocumentError
from ..frontmatter import parse_meta, split_frontmatter
from ..hashing import content_hash, fingerprint
from ..models import LoadedDoc, SourceUnit
from ..normalize import normalize_text


def load(path: Path, relative: str) -> LoadedDoc:
    try:
        raw_text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise DocumentError(f"cannot read {relative}: {exc}") from exc

    raw_meta, body = split_frontmatter(raw_text)
    body = normalize_text(body)
    if not body.strip():
        raise DocumentError(f"{relative}: document body is empty")

    meta = parse_meta(raw_meta, source_path=relative)
    units = [SourceUnit(locator="body", text=body, mode="markdown")]
    return LoadedDoc(
        meta=meta,
        units=units,
        content_hash=content_hash(units),
        fingerprint=fingerprint(meta, units),
    )
