"""Plain-text loader. Metadata comes from a sidecar file if one exists."""

from __future__ import annotations

from pathlib import Path

from ..errors import DocumentError
from ..frontmatter import parse_meta
from ..hashing import content_hash, fingerprint
from ..models import LoadedDoc, SourceUnit
from ..normalize import normalize_text, slugify
from .sidecar import load_sidecar


def load(path: Path, relative: str) -> LoadedDoc:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise DocumentError(f"cannot read {relative}: {exc}") from exc

    body = normalize_text(raw)
    if not body.strip():
        raise DocumentError(f"{relative}: file is empty")

    sidecar = load_sidecar(path)
    meta = parse_meta(
        sidecar,
        source_path=relative,
        default_doc_id=slugify(Path(relative).with_suffix("").as_posix()),
    )
    units = [SourceUnit(locator="body", text=body, mode="plain")]
    return LoadedDoc(
        meta=meta,
        units=units,
        content_hash=content_hash(units),
        fingerprint=fingerprint(meta, units),
    )
