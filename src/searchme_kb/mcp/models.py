"""Validated inputs and structured outputs for the Search Me MCP tools."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..models import CLAIM_STATUSES, DOC_TYPES, EVIDENCE_GRADES

SearchMode = Literal["hybrid", "semantic", "keyword"]
InvestigationStatus = Literal["answered", "partial", "insufficient_evidence"]

_ID_PATTERN = r"^[A-Za-z0-9_.-]+$"


def _clean_strings(
    values: list[str] | None,
    *,
    field: str,
    maximum: int = 20,
    allowed: set[str] | None = None,
) -> list[str] | None:
    if values is None:
        return None
    cleaned: list[str] = []
    for value in values:
        item = value.strip()
        if not item:
            raise ValueError(f"{field} cannot contain empty values")
        if len(item) > 100:
            raise ValueError(f"{field} values must be 100 characters or fewer")
        if allowed is not None and item not in allowed:
            raise ValueError(
                f"{field} value {item!r} is not supported; use one of {sorted(allowed)}"
            )
        if item not in cleaned:
            cleaned.append(item)
    if len(cleaned) > maximum:
        raise ValueError(f"{field} supports at most {maximum} values")
    return cleaned or None


class KnowledgeFilters(BaseModel):
    """Metadata filters. Visibility is always forced to public by the MCP layer."""

    model_config = ConfigDict(extra="forbid")

    doc_types: list[str] | None = None
    evidence_grades: list[str] | None = None
    claim_statuses: list[str] | None = None
    technologies: list[str] | None = None
    tags: list[str] | None = None

    @field_validator("doc_types")
    @classmethod
    def _doc_types(cls, value: list[str] | None) -> list[str] | None:
        return _clean_strings(value, field="doc_types", allowed=DOC_TYPES)

    @field_validator("evidence_grades")
    @classmethod
    def _evidence_grades(cls, value: list[str] | None) -> list[str] | None:
        return _clean_strings(value, field="evidence_grades", allowed=EVIDENCE_GRADES)

    @field_validator("claim_statuses")
    @classmethod
    def _claim_statuses(cls, value: list[str] | None) -> list[str] | None:
        return _clean_strings(value, field="claim_statuses", allowed=CLAIM_STATUSES)

    @field_validator("technologies", "tags")
    @classmethod
    def _open_metadata(cls, value: list[str] | None) -> list[str] | None:
        return _clean_strings(value, field="metadata filter")


class SearchKnowledgeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, Field(min_length=1, max_length=2000)]
    mode: SearchMode = "hybrid"
    top_k: Annotated[int, Field(ge=1, le=20)] = 8
    project_id: Annotated[str | None, Field(pattern=_ID_PATTERN, max_length=200)] = None
    filters: KnowledgeFilters = Field(default_factory=KnowledgeFilters)

    @field_validator("query")
    @classmethod
    def _query_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("query cannot be blank")
        return value.strip()


class ProjectDetailsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: Annotated[str, Field(min_length=1, max_length=200, pattern=_ID_PATTERN)]

    @field_validator("project_id")
    @classmethod
    def _project_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("project_id cannot be blank")
        return value.strip()


class EvidenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim: Annotated[str | None, Field(max_length=2000)] = None
    technology: Annotated[str | None, Field(max_length=200)] = None
    project_id: Annotated[str | None, Field(pattern=_ID_PATTERN, max_length=200)] = None
    doc_types: list[str] | None = None
    evidence_grades: list[str] | None = None
    limit: Annotated[int, Field(ge=1, le=20)] = 8

    @field_validator("claim", "technology")
    @classmethod
    def _evidence_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("doc_types")
    @classmethod
    def _doc_types(cls, value: list[str] | None) -> list[str] | None:
        return _clean_strings(value, field="doc_types", allowed=DOC_TYPES)

    @field_validator("evidence_grades")
    @classmethod
    def _evidence_grades(cls, value: list[str] | None) -> list[str] | None:
        return _clean_strings(value, field="evidence_grades", allowed=EVIDENCE_GRADES)

    @model_validator(mode="after")
    def _claim_or_technology(self) -> "EvidenceInput":
        if not self.claim and not self.technology:
            raise ValueError("provide claim or technology")
        return self


class InvestigateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Annotated[str, Field(min_length=1, max_length=2000)]
    top_k_per_question: Annotated[int, Field(ge=1, le=10)] = 4
    max_subquestions: Annotated[int, Field(ge=1, le=10)] = 6
    filters: KnowledgeFilters = Field(default_factory=KnowledgeFilters)

    @field_validator("question")
    @classmethod
    def _question_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("question cannot be blank")
        return value.strip()


class ListProjectsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: Annotated[str | None, Field(max_length=200)] = None

    @field_validator("query")
    @classmethod
    def _catalog_query(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class RecordMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    title: str
    doc_type: str
    evidence_grade: str
    claim_status: str
    version: str = ""
    updated_at: str = ""
    source_url: str | None = None
    urls: list[str] = Field(default_factory=list)


class PassageSource(RecordMetadata):
    section_path: str = ""
    section_heading: str = ""
    locator: str = ""


class SearchResultItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rank: int
    chunk_id: str
    score: float
    score_type: str
    passage: str
    source: PassageSource


class RetrievalError(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: str
    error: str


class RetrievalSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: SearchMode
    normalized_query: str = ""
    returned: int = 0
    fused_candidates: int = 0
    retriever: str = ""
    embedding_model: str | None = None
    errors: list[RetrievalError] = Field(default_factory=list)


class SearchKnowledgeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    mode: SearchMode
    count: int
    results: list[SearchResultItem]
    retrieval: RetrievalSummary
    note: str = (
        "Ranked passages from public records only. A technology tag is not evidence "
        "of applied experience."
    )


class ProjectSummary(RecordMetadata):
    chunk_count: int = 0
    sections: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class EvidencePassage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    passage: str
    section_path: str = ""
    section_heading: str = ""
    locator: str = ""
    char_start: int = 0
    char_end: int = 0
    source_url: str | None = None
    urls: list[str] = Field(default_factory=list)


class ProjectDetailsOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: ProjectSummary
    passage_count: int
    passages: list[EvidencePassage]


class ProjectCatalogOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str | None = None
    count: int
    projects: list[ProjectSummary]


class EvidenceOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim: str | None = None
    technology: str | None = None
    project_id: str | None = None
    count: int
    results: list[SearchResultItem]
    note: str = (
        "Passages are returned for inspection. Metadata labels and evidence grades "
        "remain attached; absence of a passage is not proof that an experience did not occur."
    )


class AssessmentOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strengths: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    evidence_gaps: list[str] = Field(default_factory=list)


class EvidenceBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected: list[dict[str, Any]] = Field(default_factory=list)
    rejected: list[dict[str, Any]] = Field(default_factory=list)


class InvestigationCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subquestions: int = 0
    retrieved_results: int = 0
    evidence_selected: int = 0
    evidence_rejected: int = 0
    conflicts: int = 0


class InvestigationOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str
    status: InvestigationStatus
    answer: str
    interpretation: dict[str, Any] = Field(default_factory=dict)
    confirmed_facts: list[dict[str, Any]] = Field(default_factory=list)
    reported_claims: list[dict[str, Any]] = Field(default_factory=list)
    interpretations: list[dict[str, Any]] = Field(default_factory=list)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    assessment: AssessmentOutput
    evidence: EvidenceBundle
    trace: dict[str, Any] = Field(default_factory=dict)
    model: dict[str, Any] = Field(default_factory=dict)
    counts: InvestigationCounts
    note: str = (
        "The investigation workflow is extractive and deterministic. It does not "
        "generate metrics, responsibilities, or production claims beyond cited excerpts."
    )


class ProfileRecord(RecordMetadata):
    chunk_count: int = 0
    sections: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class ProfessionalProfileOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    basis: str
    experience: list[ProfileRecord]
    education: list[ProfileRecord]
    projects: list[ProfileRecord]
    technical_records: list[ProfileRecord]
    narrative_records: list[ProfileRecord]
    public_work: list[ProfileRecord]
    supporting_records: list[ProfileRecord]
    documented_technologies: list[str]
    documented_tags: list[str]
    public_links: list[str]
    limitations: list[str]
