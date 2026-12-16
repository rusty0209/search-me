"""Document loaders and the path dispatcher."""

from __future__ import annotations

from pathlib import Path

from ..errors import DocumentError
from ..models import LoadedDoc
from . import json_loader, markdown_loader, pdf_loader, text_loader
from .sidecar import SIDECAR_SUFFIX, load_sidecar, sidecar_path

SUPPORTED_SUFFIXES = {".md", ".markdown", ".txt", ".json", ".pdf"}

__all__ = [
    "SUPPORTED_SUFFIXES",
    "is_supported",
    "load_path",
    "load_sidecar",
    "sidecar_path",
]


def is_supported(path: Path) -> bool:
    if path.name.endswith(SIDECAR_SUFFIX):
        return False
    return path.suffix.lower() in SUPPORTED_SUFFIXES


def load_path(path: Path, root: Path) -> list[LoadedDoc]:
    """Load one file into one or more documents, with paths relative to ``root``."""
    suffix = path.suffix.lower()
    try:
        relative = path.relative_to(root).as_posix()
    except ValueError:
        relative = path.name

    if suffix in {".md", ".markdown"}:
        return [markdown_loader.load(path, relative)]
    if suffix == ".txt":
        return [text_loader.load(path, relative)]
    if suffix == ".json":
        return json_loader.load(path, relative)
    if suffix == ".pdf":
        return [pdf_loader.load(path, relative)]
    raise DocumentError(f"unsupported file type: {path.suffix}")
