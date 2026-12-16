"""Request models for the HTTP API."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..rag.types import RetrievalFilters


PROJECT_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
_MAX_FILTER_ITEMS = 20
_MAX_FILTER_ITEM_CHARS = 100


def _clean_query(value: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError("query must contain visible text")
    if any(ord(char) < 32 and char not in "\n\t" for char in value):
        raise ValueError("query must not contain control characters")
    return cleaned


class FilterModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator(
        "doc_types", "evidence_grades", "claim_statuses", "doc_ids",
        "technologies", "tags", "visibilities", check_fields=False,
    )
    @classmethod
    def _bounded_list(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return value
        if len(value) > _MAX_FILTER_ITEMS:
            raise ValueError(f"at most {_MAX_FILTER_ITEMS} values per filter")
        if any(not item or len(item) > _MAX_FILTER_ITEM_CHARS for item in value):
            raise ValueError(f"values must be 1-{_MAX_FILTER_ITEM_CHARS} characters")
        return value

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

    @field_validator("query")
    @classmethod
    def _query_text(cls, value: str) -> str:
        return _clean_query(value)


class AskRequest(SearchRequest):
    pass


class IngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prune: bool = False
    dry_run: bool = False
    include_private: bool = False
    # Drop and rebuild the collection. Required after changing the embedding model.
    reset: bool = False


class AgentInvestigateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=2000)

    @field_validator("query")
    @classmethod
    def _query_text(cls, value: str) -> str:
        return _clean_query(value)

    filters: FilterModel | None = None
    top_k_per_question: int = Field(default=4, ge=1, le=10)
    max_subquestions: int = Field(default=6, ge=1, le=10)
    # Opt in to a model-written summary of the selected evidence (needs a configured LLM).
    synthesize: bool = False
