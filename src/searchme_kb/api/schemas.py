"""Request models for the HTTP API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ..rag.types import RetrievalFilters


class FilterModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_types: list[str] | None = None
    evidence_grades: list[str] | None = None
    claim_statuses: list[str] | None = None
    doc_ids: list[str] | None = None
    technologies: list[str] | None = None
    tags: list[str] | None = None
    visibilities: list[str] | None = None

    def to_filters(self) -> RetrievalFilters:
        return RetrievalFilters(
            doc_types=tuple(self.doc_types or ()),
            evidence_grades=tuple(self.evidence_grades or ()),
            claim_statuses=tuple(self.claim_statuses or ()),
            doc_ids=tuple(self.doc_ids or ()),
            technologies=tuple(self.technologies or ()),
            tags=tuple(self.tags or ()),
            visibilities=tuple(self.visibilities or ()),
        )


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=50)
    filters: FilterModel | None = None
    rewrite: bool | None = None
    rerank: bool | None = None


class AskRequest(SearchRequest):
    pass


class IngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prune: bool = False
    dry_run: bool = False
    include_private: bool = False


class AgentInvestigateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=2000)
    filters: FilterModel | None = None
    top_k_per_question: int = Field(default=4, ge=1, le=10)
    max_subquestions: int = Field(default=6, ge=1, le=10)
