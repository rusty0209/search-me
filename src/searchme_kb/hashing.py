"""Content hashes used for dedupe and change detection."""

from __future__ import annotations

import hashlib
import json

from .models import DocumentMeta, SourceUnit

# Bumped when the payload contract changes so existing vectors are re-indexed instead
# of serving stale payload fields. Version 2 added urls, derived_from and related_docs.
PAYLOAD_SCHEMA_VERSION = "2"

# Fields that change the payload or the meaning of the document. A change here must
# re-index the document even when the text is untouched.
_FINGERPRINT_FIELDS = (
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
    "origin",
    "derived_from",
    "urls",
    "notes",
)


def content_hash(units: list[SourceUnit]) -> str:
    """Hash of normalized text only.

    Two files with the same text are the same knowledge, whatever their metadata says,
    which is what duplicate detection keys on.
    """
    joined = "\n\n".join(unit.text for unit in units)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def fingerprint(meta: DocumentMeta, units: list[SourceUnit]) -> str:
    """Hash of text plus payload metadata, used for incremental diffing."""
    payload = {field: getattr(meta, field) for field in _FINGERPRINT_FIELDS}
    blob = json.dumps(payload, sort_keys=True, default=str)
    joined = "\n\n".join(unit.text for unit in units)
    key = f"payload-schema:{PAYLOAD_SCHEMA_VERSION}\n{blob}\n--\n{joined}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()
