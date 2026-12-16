"""YAML frontmatter parsing and metadata validation."""

from __future__ import annotations

import re
from typing import Any, Mapping

import yaml

from .errors import DocumentError
from .models import (
    CLAIM_STATUSES,
    DOC_TYPES,
    EVIDENCE_GRADES,
    VISIBILITIES,
    DocumentMeta,
)

DOC_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

REQUIRED = ("doc_id", "title", "doc_type", "evidence_grade", "claim_status", "visibility", "version", "updated_at")

DEFAULTS: dict[str, Any] = {
    "doc_type": "reference",
    "evidence_grade": "reference",
    "claim_status": "needs_evidence",
    "visibility": "private",
    "version": "0.0.0",
}


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Return ``(metadata, body)`` for a Markdown document with YAML frontmatter."""
    text = text.lstrip("\ufeff")
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise DocumentError("missing YAML frontmatter (file must start with '---')")
    end = None
    for index in range(1, len(lines)):
        if lines[index].strip() in {"---", "..."}:
            end = index
            break
    if end is None:
        raise DocumentError("unterminated YAML frontmatter")
    raw = "\n".join(lines[1:end])
    try:
        data = yaml.safe_load(raw) or {}
    except yaml.YAMLError as exc:
        raise DocumentError(f"invalid YAML frontmatter: {exc}") from exc
    if not isinstance(data, dict):
        raise DocumentError("frontmatter must be a YAML mapping")
    body = "\n".join(lines[end + 1 :])
    return data, body


def _as_list(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    raise DocumentError(f"{field} must be a string or list of strings")


def parse_meta(
    raw: Mapping[str, Any],
    *,
    source_path: str,
    default_doc_id: str | None = None,
    defaults: dict[str, Any] | None = None,
) -> DocumentMeta:
    """Validate raw metadata into a :class:`DocumentMeta`.

    Missing keys fall back to ``defaults`` (used for TXT/JSON/PDF sidecars). A document
    without ``doc_id`` may use ``default_doc_id`` derived from its path.
    """
    merged: dict[str, Any] = dict(DEFAULTS)
    if defaults:
        merged.update(defaults)
    merged.update({key: value for key, value in raw.items() if value is not None})
    if default_doc_id and "doc_id" not in merged:
        merged["doc_id"] = default_doc_id

    missing = [key for key in REQUIRED if not merged.get(key)]
    if missing:
        raise DocumentError(f"missing required metadata: {', '.join(missing)}")

    doc_id = str(merged["doc_id"]).strip()
    if not DOC_ID_RE.match(doc_id):
        raise DocumentError(
            f"invalid doc_id {doc_id!r}: use lowercase letters, digits, '.', '_' or '-'"
        )

    for field, allowed in (
        ("doc_type", DOC_TYPES),
        ("evidence_grade", EVIDENCE_GRADES),
        ("claim_status", CLAIM_STATUSES),
        ("visibility", VISIBILITIES),
    ):
        value = str(merged[field])
        if value not in allowed:
            raise DocumentError(f"invalid {field} {value!r}; expected one of {sorted(allowed)}")
        merged[field] = value

    updated_at = str(merged["updated_at"])
    if not DATE_RE.match(updated_at):
        raise DocumentError(f"updated_at must be YYYY-MM-DD, got {updated_at!r}")

    attribution = merged.get("attribution") or {}
    if not isinstance(attribution, Mapping):
        raise DocumentError("attribution must be a mapping")

    known = {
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
    extra = {key: value for key, value in merged.items() if key not in known}

    return DocumentMeta(
        doc_id=doc_id,
        title=str(merged["title"]).strip(),
        doc_type=str(merged["doc_type"]),
        evidence_grade=str(merged["evidence_grade"]),
        claim_status=str(merged["claim_status"]),
        visibility=str(merged["visibility"]),
        version=str(merged["version"]),
        updated_at=updated_at,
        source_path=source_path,
        origin=str(attribution.get("origin", "") or merged.get("origin", "") or source_path),
        derived_from=_as_list(attribution.get("derived_from"), "attribution.derived_from"),
        urls=_as_list(attribution.get("urls"), "attribution.urls"),
        period=(str(merged["period"]) if merged.get("period") else None),
        technologies=_as_list(merged.get("technologies"), "technologies"),
        tags=_as_list(merged.get("tags"), "tags"),
        related_docs=_as_list(merged.get("related_docs"), "related_docs"),
        notes=(str(merged["notes"]) if merged.get("notes") else None),
        extra=extra,
    )
