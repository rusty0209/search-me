"""Core data types shared by loaders, chunkers, stores and the pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

DOC_TYPES = {
    "professional_experience",
    "project",
    "architecture",
    "technology",
    "evaluation",
    "education",
    "repository",
    "narrative",
    "source_document",
    "reference",
}

EVIDENCE_GRADES = {
    "production",
    "prototype",
    "experiment",
    "coursework",
    "personal",
    "reference",
}

CLAIM_STATUSES = {"verified", "user_provided", "needs_evidence"}

VISIBILITIES = {"public", "private"}

MODES = {"markdown", "plain"}


@dataclass
class DocumentMeta:
    """Validated document metadata.

    ``attribution`` is flattened into three fields so it can be stored directly in a
    vector payload without nested-object filtering problems.
    """

    doc_id: str
    title: str
    doc_type: str
    evidence_grade: str
    claim_status: str
    visibility: str
    version: str
    updated_at: str
    source_path: str
    origin: str = ""
    derived_from: list[str] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)
    period: str | None = None
    technologies: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    related_docs: list[str] = field(default_factory=list)
    notes: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def payload_fields(self) -> dict[str, Any]:
        """Metadata copied onto every chunk payload."""
        return {
            "doc_id": self.doc_id,
            "title": self.title,
            "doc_type": self.doc_type,
            "evidence_grade": self.evidence_grade,
            "claim_status": self.claim_status,
            "visibility": self.visibility,
            "version": self.version,
            "updated_at": self.updated_at,
            "source_path": self.source_path,
            "attribution_origin": self.origin,
            "derived_from": list(self.derived_from),
            "urls": list(self.urls),
            "related_docs": list(self.related_docs),
            "period": self.period,
            "technologies": list(self.technologies),
            "tags": list(self.tags),
        }


@dataclass
class SourceUnit:
    """A unit of text that offsets are relative to.

    Markdown and text documents use a single ``body`` unit. PDFs use one unit per page,
    so a chunk never spans pages and ``locator`` stays meaningful for citations.
    """

    locator: str
    text: str
    mode: str = "plain"


@dataclass
class LoadedDoc:
    meta: DocumentMeta
    units: list[SourceUnit]
    content_hash: str
    fingerprint: str

    @property
    def doc_id(self) -> str:
        return self.meta.doc_id


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    ordinal: int
    text: str
    section_path: str
    locator: str
    char_start: int
    char_end: int


@dataclass
class VectorPoint:
    id: str
    vector: list[float]
    payload: dict[str, Any]


@dataclass
class SearchHit:
    """A vector-store hit. Payload carries the chunk text and metadata."""

    id: str
    score: float
    payload: dict[str, Any]


@dataclass
class IngestStats:
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    duplicates: int = 0
    deleted: int = 0
    failed: int = 0
    missing_from_source: int = 0
    chunks_written: int = 0
    errors: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "added": self.added,
            "updated": self.updated,
            "unchanged": self.unchanged,
            "duplicates": self.duplicates,
            "deleted": self.deleted,
            "failed": self.failed,
            "missing_from_source": self.missing_from_source,
            "chunks_written": self.chunks_written,
            "errors": list(self.errors),
        }
