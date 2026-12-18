"""Retrieval data types shared by the retriever, API and tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable


def _as_tuple(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(str(item) for item in value)


@dataclass(frozen=True)
class ChunkRecord:
    """A chunk as stored in the vector index, without the vector."""

    chunk_id: str
    doc_id: str
    text: str
    title: str
    section_path: str
    locator: str
    source_path: str
    doc_type: str
    evidence_grade: str
    claim_status: str
    visibility: str
    version: str
    updated_at: str
    ordinal: int = 0
    char_start: int = 0
    char_end: int = 0
    urls: tuple[str, ...] = ()
    technologies: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()

    @property
    def source_url(self) -> str | None:
        return self.urls[0] if self.urls else None

    @property
    def section_heading(self) -> str:
        return self.section_path.split(" > ")[-1] if self.section_path else ""

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "ChunkRecord":
        """Build a record from a chunk payload.

        Missing optional metadata is tolerated so a payload written by an older
        ingestion version does not crash retrieval. Identity fields are required.
        """
        for required in ("chunk_id", "doc_id", "text"):
            if not payload.get(required):
                raise ValueError(f"chunk payload is missing {required}")
        urls = _as_tuple(payload.get("urls"))
        return cls(
            chunk_id=str(payload["chunk_id"]),
            doc_id=str(payload["doc_id"]),
            text=str(payload["text"]),
            title=str(payload.get("title") or ""),
            section_path=str(payload.get("section_path") or ""),
            locator=str(payload.get("locator") or ""),
            source_path=str(payload.get("source_path") or ""),
            doc_type=str(payload.get("doc_type") or ""),
            evidence_grade=str(payload.get("evidence_grade") or ""),
            claim_status=str(payload.get("claim_status") or ""),
            visibility=str(payload.get("visibility") or ""),
            version=str(payload.get("version") or ""),
            updated_at=str(payload.get("updated_at") or ""),
            ordinal=int(payload.get("ordinal") or 0),
            char_start=int(payload.get("char_start") or 0),
            char_end=int(payload.get("char_end") or 0),
            urls=urls,
            technologies=_as_tuple(payload.get("technologies")),
            tags=_as_tuple(payload.get("tags")),
        )

    def public_dict(self, *, include_text: bool = True) -> dict[str, Any]:
        data: dict[str, Any] = {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "title": self.title,
            "doc_type": self.doc_type,
            "evidence_grade": self.evidence_grade,
            "claim_status": self.claim_status,
            "version": self.version,
            "updated_at": self.updated_at,
            "section_path": self.section_path,
            "section_heading": self.section_heading,
            "locator": self.locator,
            "char_start": self.char_start,
            "char_end": self.char_end,
            "source_path": self.source_path,
            "source_url": self.source_url,
            "urls": list(self.urls),
        }
        if include_text:
            data["text"] = self.text
        return data


@dataclass
class RankedChunk:
    """A chunk with every score that contributed to its final rank."""

    record: ChunkRecord
    fused_score: float = 0.0
    dense_score: float | None = None
    sparse_score: float | None = None
    dense_rank: int | None = None
    sparse_rank: int | None = None
    rerank_score: float | None = None

    @property
    def score(self) -> float:
        return self.rerank_score if self.rerank_score is not None else self.fused_score

    @property
    def score_type(self) -> str:
        return "rerank" if self.rerank_score is not None else "fused_rrf"

    def as_dict(self, *, rank: int | None = None, include_text: bool = True) -> dict[str, Any]:
        data = self.record.public_dict(include_text=include_text)
        data.update(
            {
                "rank": rank,
                "score": self.score,
                "score_type": self.score_type,
                "fused_score": self.fused_score,
                "dense_score": self.dense_score,
                "sparse_score": self.sparse_score,
                "rerank_score": self.rerank_score,
                "dense_rank": self.dense_rank,
                "sparse_rank": self.sparse_rank,
            }
        )
        return data


@dataclass(frozen=True)
class RetrievalFilters:
    """Metadata filter. Values within a field are OR; fields are AND."""

    doc_types: tuple[str, ...] = ()
    evidence_grades: tuple[str, ...] = ()
    claim_statuses: tuple[str, ...] = ()
    doc_ids: tuple[str, ...] = ()
    technologies: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    visibilities: tuple[str, ...] = ()

    def with_visibility(self, visibilities: Iterable[str]) -> "RetrievalFilters":
        return RetrievalFilters(
            doc_types=self.doc_types,
            evidence_grades=self.evidence_grades,
            claim_statuses=self.claim_statuses,
            doc_ids=self.doc_ids,
            technologies=self.technologies,
            tags=self.tags,
            visibilities=tuple(visibilities),
        )

    def as_dict(self) -> dict[str, list[str]]:
        return {
            "doc_types": list(self.doc_types),
            "evidence_grades": list(self.evidence_grades),
            "claim_statuses": list(self.claim_statuses),
            "doc_ids": list(self.doc_ids),
            "technologies": list(self.technologies),
            "tags": list(self.tags),
            "visibilities": list(self.visibilities),
        }

    def to_store_filter(self) -> dict[str, list[str]]:
        mapping = {
            "doc_type": self.doc_types,
            "evidence_grade": self.evidence_grades,
            "claim_status": self.claim_statuses,
            "doc_id": self.doc_ids,
            "technologies": self.technologies,
            "tags": self.tags,
            "visibility": self.visibilities,
        }
        return {field: list(values) for field, values in mapping.items() if values}

    def matches(self, record: ChunkRecord) -> bool:
        def any_in(actual: str, wanted: tuple[str, ...]) -> bool:
            return not wanted or actual in wanted

        def overlap(actual: tuple[str, ...], wanted: tuple[str, ...]) -> bool:
            return not wanted or bool(set(actual) & set(wanted))

        return (
            any_in(record.doc_type, self.doc_types)
            and any_in(record.evidence_grade, self.evidence_grades)
            and any_in(record.claim_status, self.claim_statuses)
            and any_in(record.doc_id, self.doc_ids)
            and any_in(record.visibility, self.visibilities)
            and overlap(record.technologies, self.technologies)
            and overlap(record.tags, self.tags)
        )


@dataclass
class ContextChunk:
    """A ranked chunk selected for the prompt, possibly truncated."""

    ranked: RankedChunk
    text: str
    estimated_tokens: int
    truncated: bool = False

    @property
    def record(self) -> ChunkRecord:
        return self.ranked.record

    def as_dict(self, *, rank: int, include_text: bool = True) -> dict[str, Any]:
        data = self.ranked.as_dict(rank=rank, include_text=False)
        data["text"] = self.text
        data["used_text"] = self.text
        data["original_text"] = self.record.text
        data["truncated"] = self.truncated
        data["estimated_tokens"] = self.estimated_tokens
        if not include_text:
            data.pop("text", None)
            data.pop("used_text", None)
            data.pop("original_text", None)
        return data


@dataclass
class ContextSelection:
    chunks: list[ContextChunk] = field(default_factory=list)
    total_tokens: int = 0
    dropped_chunks: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "selected_chunk_ids": [chunk.record.chunk_id for chunk in self.chunks],
            "total_estimated_tokens": self.total_tokens,
            "dropped": list(self.dropped_chunks),
        }
