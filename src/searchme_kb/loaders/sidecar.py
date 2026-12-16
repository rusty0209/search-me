"""Sidecar metadata lookup shared by the non-Markdown loaders."""

from __future__ import annotations

import json
from pathlib import Path

from ..errors import DocumentError

SIDECAR_SUFFIX = ".meta.json"


def sidecar_path(path: Path) -> Path:
    return path.parent / f"{path.name}{SIDECAR_SUFFIX}"


def load_sidecar(path: Path) -> dict:
    """Read ``<filename>.meta.json`` if present."""
    candidate = sidecar_path(path)
    if not candidate.exists():
        return {}
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DocumentError(f"unreadable sidecar {candidate.name}: {exc}") from exc
    if not isinstance(data, dict):
        raise DocumentError(f"sidecar {candidate.name} must contain a JSON object")
    return data
