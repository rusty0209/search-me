"""Data types for the investigation workflow."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ResearchSubquestion:
    id: str
    question: str
    retrieval_query: str
    rationale: str
    focus: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "question": self.question,
            "retrieval_query": self.retrieval_query,
            "rationale": self.rationale,
            "focus": self.focus,
        }


@dataclass
class EvidenceItem:
    """A retrieved chunk, its provenance, and why it was or was not used."""

    chunk_id: str
    doc_id: str
    title: str
    section_path: str
    section_heading: str
    locator: str
    source_path: str
    source_url: str | None
    urls: list[str]
    text: str
    claim_status: str
    evidence_grade: str
    doc_type: str
    score: float
    fused_score: float | None
    score_type: str
    retrieved_by: list[str] = field(default_factory=list)
    matched_terms: list[str] = field(default_factory=list)
    coverage: float = 0.0
    support_label: str = "needs_evidence"
    scope_warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "title": self.title,
            "section_path": self.section_path,
            "section_heading": self.section_heading,
            "locator": self.locator,
            "source_path": self.source_path,
            "source_url": self.source_url,
            "urls": list(self.urls),
            "text": self.text,
            "claim_status": self.claim_status,
            "evidence_grade": self.evidence_grade,
            "doc_type": self.doc_type,
            "score": self.score,
            "fused_score": self.fused_score,
            "score_type": self.score_type,
            "retrieved_by": list(self.retrieved_by),
            "support_label": self.support_label,
            "scope_warnings": list(self.scope_warnings),
            "relevance": {
                "coverage": round(self.coverage, 4),
                "matched_terms": list(self.matched_terms),
                "method": "query_term_coverage",
            },
        }
