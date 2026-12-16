"""JSON loader.

Accepts a single document object, a list of documents, or ``{"documents": [...]}``.
Each item may provide metadata fields plus ``text`` or ``sections``. Sections are
rendered as Markdown headings so the heading-aware chunker keeps section paths.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..errors import DocumentError
from ..frontmatter import parse_meta
from ..hashing import content_hash, fingerprint
from ..models import LoadedDoc, SourceUnit
from ..normalize import normalize_text, slugify
from .sidecar import load_sidecar

_RESERVED = {"text", "sections", "documents"}
_META_KEYS = {
    "doc_id",
    "title",
    "doc_type",
    "evidence_grade",
    "claim_status",
    "visibility",
    "version",
    "updated_at",
    "period",
    "technologies",
    "tags",
    "related_docs",
    "attribution",
    "notes",
}


def _items(data: Any, relative: str) -> list[dict[str, Any]]:
    if isinstance(data, dict) and "documents" in data:
        data = data["documents"]
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return data
    raise DocumentError(f"{relative}: JSON must be an object or a list of objects")


def _render(item: dict[str, Any], relative: str) -> str:
    if "sections" in item:
        sections = item["sections"]
        if not isinstance(sections, list):
            raise DocumentError(f"{relative}: 'sections' must be a list")
        parts: list[str] = []
        for section in sections:
            if not isinstance(section, dict) or "text" not in section:
                raise DocumentError(f"{relative}: each section needs 'heading' and 'text'")
            heading = str(section.get("heading", "")).strip()
            text = str(section["text"]).strip()
            parts.append(f"## {heading}\n\n{text}" if heading else text)
        return "\n\n".join(parts)
    if "text" in item:
        return str(item["text"])
    raise DocumentError(f"{relative}: document needs 'text' or 'sections'")


def load(path: Path, relative: str) -> list[LoadedDoc]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DocumentError(f"cannot read {relative}: {exc}") from exc

    sidecar = load_sidecar(path)
    base_slug = slugify(Path(relative).with_suffix("").as_posix())
    items = _items(data, relative)
    if not items:
        raise DocumentError(f"{relative}: no documents in file")

    docs: list[LoadedDoc] = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise DocumentError(f"{relative}: document {index} must be an object")
        body = normalize_text(_render(item, relative))
        if not body.strip():
            raise DocumentError(f"{relative}: document {index} has empty text")

        raw_meta = dict(sidecar)
        raw_meta.update({key: item[key] for key in _META_KEYS if key in item})
        default_id = base_slug if index == 0 else f"{base_slug}-{index + 1}"
        meta = parse_meta(raw_meta, source_path=relative, default_doc_id=default_id)
        units = [SourceUnit(locator="body", text=body, mode="markdown")]
        docs.append(
            LoadedDoc(
                meta=meta,
                units=units,
                content_hash=content_hash(units),
                fingerprint=fingerprint(meta, units),
            )
        )
    return docs
