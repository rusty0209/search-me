"""PDF loader: one source unit per page, so a chunk never spans pages."""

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
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - dependency documented
        raise DocumentError("PDF ingestion needs pypdf: pip install 'searchme-kb'") from exc

    try:
        reader = PdfReader(str(path))
        pages = [(page.extract_text() or "") for page in reader.pages]
    except Exception as exc:  # pypdf raises several unrelated types
        raise DocumentError(f"cannot read PDF {relative}: {exc}") from exc

    units: list[SourceUnit] = []
    for number, text in enumerate(pages, start=1):
        normalized = normalize_text(text)
        if normalized.strip():
            units.append(SourceUnit(locator=f"page-{number}", text=normalized, mode="plain"))
    if not units:
        raise DocumentError(f"{relative}: no extractable text (scanned PDF?)")

    sidecar = load_sidecar(path)
    meta = parse_meta(
        sidecar,
        source_path=relative,
        default_doc_id=slugify(Path(relative).with_suffix("").as_posix()),
        defaults={"title": Path(relative).stem.replace("-", " ").replace("_", " ")},
    )
    return LoadedDoc(
        meta=meta,
        units=units,
        content_hash=content_hash(units),
        fingerprint=fingerprint(meta, units),
    )
