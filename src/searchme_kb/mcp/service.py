"""Tool implementations shared by the MCP server and its tests.

The MCP layer never allows a private visibility filter through. It always adds
``visibilities=("public",)`` before calling retrieval or the investigation agent, even
when the underlying process has ``ALLOW_PRIVATE_DOCUMENTS`` enabled for another surface.
"""

from __future__ import annotations

from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from ..agent import InvestigationAgent
from ..rag.service import RAGService
from ..rag.types import RetrievalFilters
from .errors import MCPNotFoundError, MCPToolInputError, MCPToolServiceError
from .models import (
    AssessmentOutput,
    EvidenceBundle,
    EvidenceInput,
    EvidenceOutput,
    EvidencePassage,
    InvestigationCounts,
    InvestigationOutput,
    KnowledgeFilters,
    ListProjectsInput,
    PassageSource,
    ProfessionalProfileOutput,
    ProfileRecord,
    ProjectCatalogOutput,
    ProjectDetailsInput,
    ProjectDetailsOutput,
    ProjectSummary,
    RecordMetadata,
    RetrievalError,
    RetrievalSummary,
    InvestigateInput,
    SearchKnowledgeInput,
    SearchKnowledgeOutput,
    SearchResultItem,
)

InputModel = TypeVar("InputModel", bound=BaseModel)

_TECHNICAL_DOC_TYPES = {"architecture", "evaluation", "technology"}
_PROFILE_LIMITATIONS = [
    "The profile is built from public knowledge-base records only.",
    "Technology and tag indexes record mentions in source documents; they are not proof of proficiency, seniority, or production use.",
    "Coursework, personal, prototype, experiment, and reference records are not relabelled as professional experience.",
    "Absence of a record or passage is not proof that an experience did not occur.",
]


def _validate(model: type[InputModel], data: dict[str, Any]) -> InputModel:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        details = []
        for error in exc.errors()[:8]:
            location = ".".join(str(part) for part in error.get("loc", ())) or "input"
            details.append(f"{location}: {error.get('msg', 'invalid value')}")
        raise MCPToolInputError("; ".join(details)) from exc


def _record_metadata(record: dict[str, Any]) -> RecordMetadata:
    return RecordMetadata(
        doc_id=str(record.get("doc_id") or ""),
        title=str(record.get("title") or ""),
        doc_type=str(record.get("doc_type") or ""),
        evidence_grade=str(record.get("evidence_grade") or ""),
        claim_status=str(record.get("claim_status") or ""),
        version=str(record.get("version") or ""),
        updated_at=str(record.get("updated_at") or ""),
        source_url=record.get("source_url"),
        urls=list(record.get("urls") or []),
    )


def _project_summary(record: dict[str, Any]) -> ProjectSummary:
    metadata = _record_metadata(record).model_dump()
    return ProjectSummary(
        **metadata,
        chunk_count=int(record.get("chunk_count") or 0),
        sections=list(record.get("sections") or []),
        technologies=sorted(record.get("technologies") or []),
        tags=sorted(record.get("tags") or []),
    )


def _profile_record(record: dict[str, Any]) -> ProfileRecord:
    metadata = _record_metadata(record).model_dump()
    return ProfileRecord(
        **metadata,
        chunk_count=int(record.get("chunk_count") or 0),
        sections=list(record.get("sections") or []),
        technologies=sorted(record.get("technologies") or []),
        tags=sorted(record.get("tags") or []),
    )


def _passage_source(result: dict[str, Any]) -> PassageSource:
    metadata = _record_metadata(result).model_dump()
    return PassageSource(
        **metadata,
        section_path=str(result.get("section_path") or ""),
        section_heading=str(result.get("section_heading") or ""),
        locator=str(result.get("locator") or ""),
    )


def _search_item(result: dict[str, Any]) -> SearchResultItem:
    return SearchResultItem(
        rank=int(result.get("rank") or 0),
        chunk_id=str(result.get("chunk_id") or ""),
        score=float(result.get("score") or 0.0),
        score_type=str(result.get("score_type") or ""),
        passage=str(result.get("text") or ""),
        source=_passage_source(result),
    )


def _retrieval_summary(
    payload: dict[str, Any], *, mode: str
) -> RetrievalSummary:
    metadata = payload.get("retrieval_metadata") or {}
    stage_counts = metadata.get("stage_counts") or {}
    errors = [
        RetrievalError(stage=str(item.get("stage") or ""), error=str(item.get("error") or ""))
        for item in (metadata.get("errors") or [])
        if isinstance(item, dict)
    ]
    return RetrievalSummary(
        mode=mode,  # type: ignore[arg-type]
        normalized_query=str(metadata.get("normalized_query") or ""),
        returned=int(stage_counts.get("returned") or 0),
        fused_candidates=int(stage_counts.get("fused_candidates") or 0),
        retriever=str(metadata.get("fusion") or ""),
        embedding_model=metadata.get("embedding_model"),
        errors=errors,
    )


def _strip_internal_keys(value: Any) -> Any:
    """Remove local source-path bookkeeping from nested agent output."""
    if isinstance(value, dict):
        return {
            key: _strip_internal_keys(item)
            for key, item in value.items()
            if key not in {"source_path"}
        }
    if isinstance(value, list):
        return [_strip_internal_keys(item) for item in value]
    return value


class CandidateKnowledgeTools:
    """Validated MCP tool operations over a public RAGService facade."""

    def __init__(self, service: RAGService, agent: InvestigationAgent | None = None) -> None:
        self.service = service
        self.agent = agent or InvestigationAgent(service)

    def _public_filters(
        self,
        filters: KnowledgeFilters | None = None,
        *,
        project_id: str | None = None,
        technologies: tuple[str, ...] = (),
        doc_types: tuple[str, ...] = (),
        evidence_grades: tuple[str, ...] = (),
        doc_ids: tuple[str, ...] = (),
    ) -> RetrievalFilters:
        selected = filters or KnowledgeFilters()
        resolved_doc_ids = tuple(doc_ids)
        if project_id:
            project = self.service.project(project_id)
            if project is None:
                raise MCPNotFoundError(f"project not found: {project_id}")
            resolved_doc_ids = (str(project["doc_id"]),)
        return RetrievalFilters(
            doc_types=tuple(selected.doc_types or ()) + tuple(doc_types),
            evidence_grades=tuple(selected.evidence_grades or ()) + tuple(evidence_grades),
            claim_statuses=tuple(selected.claim_statuses or ()),
            technologies=tuple(selected.technologies or ()) + tuple(technologies),
            tags=tuple(selected.tags or ()),
            doc_ids=resolved_doc_ids,
            visibilities=("public",),
        )

    def search_candidate_knowledge(
        self,
        *,
        query: str,
        mode: str = "hybrid",
        top_k: int = 8,
        project_id: str | None = None,
        filters: KnowledgeFilters | None = None,
    ) -> SearchKnowledgeOutput:
        request = _validate(
            SearchKnowledgeInput,
            {
                "query": query,
                "mode": mode,
                "top_k": top_k,
                "project_id": project_id,
                "filters": filters or KnowledgeFilters(),
            },
        )
        retrieval_filters = self._public_filters(request.filters, project_id=request.project_id)
        try:
            payload = self.service.search(
                request.query,
                filters=retrieval_filters,
                top_k=request.top_k,
                mode=request.mode,
            )
        except ValueError as exc:
            raise MCPToolInputError(str(exc)) from exc
        except Exception as exc:
            raise MCPToolServiceError(
                "search_candidate_knowledge could not query the retrieval service"
            ) from exc
        results = [_search_item(result) for result in payload.get("results") or []]
        return SearchKnowledgeOutput(
            query=request.query,
            mode=request.mode,
            count=len(results),
            results=results,
            retrieval=_retrieval_summary(payload, mode=request.mode),
        )

    def get_project_details(self, *, project_id: str) -> ProjectDetailsOutput:
        request = _validate(ProjectDetailsInput, {"project_id": project_id})
        try:
            project = self.service.project(request.project_id)
        except Exception as exc:
            raise MCPToolServiceError(
                "get_project_details could not read the project catalog"
            ) from exc
        if project is None:
            raise MCPNotFoundError(f"project not found: {request.project_id}")
        passages = [
            EvidencePassage(
                chunk_id=str(chunk.get("chunk_id") or ""),
                passage=str(chunk.get("text") or ""),
                section_path=str(chunk.get("section_path") or ""),
                section_heading=str(chunk.get("section_heading") or ""),
                locator=str(chunk.get("locator") or ""),
                char_start=int(chunk.get("char_start") or 0),
                char_end=int(chunk.get("char_end") or 0),
                source_url=chunk.get("source_url"),
                urls=list(chunk.get("urls") or []),
            )
            for chunk in project.get("chunks") or []
        ]
        return ProjectDetailsOutput(
            project=_project_summary(project),
            passage_count=len(passages),
            passages=passages,
        )

    def get_evidence(
        self,
        *,
        claim: str | None = None,
        technology: str | None = None,
        project_id: str | None = None,
        doc_types: list[str] | None = None,
        evidence_grades: list[str] | None = None,
        limit: int = 8,
    ) -> EvidenceOutput:
        request = _validate(
            EvidenceInput,
            {
                "claim": claim,
                "technology": technology,
                "project_id": project_id,
                "doc_types": doc_types,
                "evidence_grades": evidence_grades,
                "limit": limit,
            },
        )
        query_parts = [part for part in (request.claim, request.technology) if part]
        query = " ".join(dict.fromkeys(query_parts))
        retrieval_filters = self._public_filters(
            project_id=request.project_id,
            technologies=(request.technology,) if request.technology else (),
            doc_types=tuple(request.doc_types or ()),
            evidence_grades=tuple(request.evidence_grades or ()),
        )
        try:
            payload = self.service.search(
                query,
                filters=retrieval_filters,
                top_k=request.limit,
            )
        except ValueError as exc:
            raise MCPToolInputError(str(exc)) from exc
        except Exception as exc:
            raise MCPToolServiceError(
                "get_evidence could not query the retrieval service"
            ) from exc
        results = [_search_item(result) for result in payload.get("results") or []]
        return EvidenceOutput(
            claim=request.claim,
            technology=request.technology,
            project_id=request.project_id,
            count=len(results),
            results=results,
        )

    def investigate_candidate(
        self,
        *,
        question: str,
        top_k_per_question: int = 4,
        max_subquestions: int = 6,
        filters: KnowledgeFilters | None = None,
    ) -> InvestigationOutput:
        request = _validate(
            InvestigateInput,
            {
                "question": question,
                "top_k_per_question": top_k_per_question,
                "max_subquestions": max_subquestions,
                "filters": filters or KnowledgeFilters(),
            },
        )
        retrieval_filters = self._public_filters(request.filters)
        try:
            payload = _strip_internal_keys(
                self.agent.investigate(
                    request.question,
                    filters=retrieval_filters,
                    top_k_per_question=request.top_k_per_question,
                    max_subquestions=request.max_subquestions,
                )
            )
        except Exception as exc:
            raise MCPToolServiceError(
                "investigate_candidate could not complete the investigation"
            ) from exc
        assessment = payload.get("assessment") or {}
        evidence = payload.get("evidence") or {}
        return InvestigationOutput(
            question=str(payload.get("question") or request.question),
            status=payload.get("status", "insufficient_evidence"),
            answer=str(payload.get("answer") or ""),
            interpretation=payload.get("interpretation") or {},
            confirmed_facts=list(payload.get("confirmed_facts") or []),
            reported_claims=list(payload.get("reported_claims") or []),
            interpretations=list(payload.get("interpretations") or []),
            citations=list(payload.get("citations") or []),
            assessment=AssessmentOutput(
                strengths=list(assessment.get("strengths") or []),
                limitations=list(assessment.get("limitations") or []),
                evidence_gaps=list(assessment.get("evidence_gaps") or []),
            ),
            evidence=EvidenceBundle(
                selected=list(evidence.get("selected") or []),
                rejected=list(evidence.get("rejected") or []),
            ),
            trace=payload.get("trace") or {},
            model=payload.get("model") or {},
            counts=InvestigationCounts(**(payload.get("counts") or {})),
        )

    def list_projects(self, *, query: str | None = None) -> ProjectCatalogOutput:
        request = _validate(ListProjectsInput, {"query": query})
        try:
            projects = self.service.projects()
        except Exception as exc:
            raise MCPToolServiceError(
                "list_projects could not read the project catalog"
            ) from exc
        if request.query:
            needle = request.query.casefold()
            projects = [
                project
                for project in projects
                if needle
                in " ".join(
                    [
                        str(project.get("doc_id") or ""),
                        str(project.get("title") or ""),
                        " ".join(project.get("technologies") or []),
                        " ".join(project.get("tags") or []),
                        " ".join(project.get("sections") or []),
                    ]
                ).casefold()
            ]
        items = [_project_summary(project) for project in projects]
        return ProjectCatalogOutput(query=request.query, count=len(items), projects=items)

    def get_professional_profile(self) -> ProfessionalProfileOutput:
        try:
            records = self.service.sources()
        except Exception as exc:
            raise MCPToolServiceError(
                "get_professional_profile could not read the public source catalog"
            ) from exc
        grouped: dict[str, list[ProfileRecord]] = {
            "experience": [],
            "education": [],
            "projects": [],
            "technical_records": [],
            "narrative_records": [],
            "public_work": [],
            "supporting_records": [],
        }
        technologies: set[str] = set()
        tags: set[str] = set()
        links: set[str] = set()
        for record in records:
            item = _profile_record(record)
            technologies.update(item.technologies)
            tags.update(item.tags)
            links.update(item.urls)
            if item.source_url:
                links.add(item.source_url)
            doc_type = item.doc_type
            if doc_type == "professional_experience":
                grouped["experience"].append(item)
            elif doc_type == "education":
                grouped["education"].append(item)
            elif doc_type == "project":
                grouped["projects"].append(item)
            elif doc_type in _TECHNICAL_DOC_TYPES:
                grouped["technical_records"].append(item)
            elif doc_type == "narrative":
                grouped["narrative_records"].append(item)
            elif doc_type == "repository":
                grouped["public_work"].append(item)
            else:
                grouped["supporting_records"].append(item)
        return ProfessionalProfileOutput(
            name="Rusty Parker",
            basis=(
                "Structured catalog of public knowledge-base records. Role, education, "
                "project and technology entries are source metadata, not a generated narrative."
            ),
            experience=grouped["experience"],
            education=grouped["education"],
            projects=grouped["projects"],
            technical_records=grouped["technical_records"],
            narrative_records=grouped["narrative_records"],
            public_work=grouped["public_work"],
            supporting_records=grouped["supporting_records"],
            documented_technologies=sorted(technologies),
            documented_tags=sorted(tags),
            public_links=sorted(links),
            limitations=_PROFILE_LIMITATIONS,
        )
