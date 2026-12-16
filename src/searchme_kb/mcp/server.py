"""Official Python MCP SDK server exposing the Search Me research tools.

Run over stdio with ``searchme-mcp`` or ``python -m searchme_kb.mcp``. The server is
independent of the FastAPI app and frontend; both reuse ``RAGService`` and
``InvestigationAgent`` rather than duplicating retrieval logic.
"""

from __future__ import annotations

from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from ..agent import InvestigationAgent
from ..config import Settings
from ..embeddings import build_embedder
from ..rag.service import RAGService
from ..store import build_store
from .errors import MCPToolErrorBase
from .models import (
    EvidenceOutput,
    InvestigationOutput,
    KnowledgeFilters,
    ProfessionalProfileOutput,
    ProjectCatalogOutput,
    ProjectDetailsOutput,
    SearchKnowledgeOutput,
)
from .service import CandidateKnowledgeTools

INSTRUCTIONS = """\
Investigate Rusty Parker's public professional knowledge base.

Use search_candidate_knowledge for ranked passages, get_evidence for a claim or
technology, get_project_details for a complete public project record, and
investigate_candidate for an evidence-first research brief. The investigation is
extractive and deterministic; it does not invent metrics, responsibilities, production
claims, or expertise from technology tags. Private documents are never returned.
"""


def _runtime_tools() -> CandidateKnowledgeTools:
    settings = Settings.from_env()
    store = build_store("qdrant" if settings.qdrant_url else "memory", settings)
    embedder = build_embedder(settings)
    service = RAGService(settings, store, embedder)
    return CandidateKnowledgeTools(service, InvestigationAgent(service))


def _translate(exc: Exception) -> ToolError:
    if isinstance(exc, MCPToolErrorBase):
        return ToolError(str(exc))
    return ToolError("unexpected internal error while running the Search Me tool")


def build_server(
    *,
    service: RAGService | None = None,
    tools: CandidateKnowledgeTools | None = None,
) -> FastMCP:
    """Build an MCP server, optionally with an injected service for tests."""
    if tools is None:
        tools = CandidateKnowledgeTools(service) if service is not None else _runtime_tools()

    server = FastMCP("search-me", instructions=INSTRUCTIONS)

    @server.tool(structured_output=True)
    def search_candidate_knowledge(
        query: Annotated[str, Field(min_length=1, max_length=2000)],
        mode: Literal["hybrid", "semantic", "keyword"] = "hybrid",
        top_k: Annotated[int, Field(ge=1, le=20)] = 8,
        project_id: Annotated[str | None, Field(max_length=200)] = None,
        doc_types: Annotated[list[str] | None, Field(max_length=20)] = None,
        evidence_grades: Annotated[list[str] | None, Field(max_length=20)] = None,
        claim_statuses: Annotated[list[str] | None, Field(max_length=20)] = None,
        technologies: Annotated[list[str] | None, Field(max_length=20)] = None,
        tags: Annotated[list[str] | None, Field(max_length=20)] = None,
    ) -> SearchKnowledgeOutput:
        """Search public candidate knowledge semantically, by keyword, or hybrid.

        Returns ranked passages with document metadata, retrieval mode and scores. All
        results are restricted to records marked public.
        """
        try:
            return tools.search_candidate_knowledge(
                query=query,
                mode=mode,
                top_k=top_k,
                project_id=project_id,
                filters=KnowledgeFilters(
                    doc_types=doc_types,
                    evidence_grades=evidence_grades,
                    claim_statuses=claim_statuses,
                    technologies=technologies,
                    tags=tags,
                ),
            )
        except Exception as exc:
            raise _translate(exc) from exc

    @server.tool(structured_output=True)
    def get_project_details(project_id: str) -> ProjectDetailsOutput:
        """Return one complete public project record and its source passages.

        ``project_id`` accepts a full document ID such as ``project.query-rewrite`` or
        a unique short ID such as ``query-rewrite``. Missing and private records are not
        disclosed.
        """
        try:
            return tools.get_project_details(project_id=project_id)
        except Exception as exc:
            raise _translate(exc) from exc

    @server.tool(structured_output=True)
    def get_evidence(
        claim: Annotated[str | None, Field(max_length=2000)] = None,
        technology: Annotated[str | None, Field(max_length=200)] = None,
        project_id: Annotated[str | None, Field(max_length=200)] = None,
        doc_types: Annotated[list[str] | None, Field(max_length=20)] = None,
        evidence_grades: Annotated[list[str] | None, Field(max_length=20)] = None,
        limit: Annotated[int, Field(ge=1, le=20)] = 8,
    ) -> EvidenceOutput:
        """Retrieve supporting public passages for a claim or a technology.

        Supply ``claim``, ``technology``, or both. A technology also acts as a metadata
        filter. Results preserve claim status and evidence grade; they are not a
        proficiency score.
        """
        try:
            return tools.get_evidence(
                claim=claim,
                technology=technology,
                project_id=project_id,
                doc_types=doc_types,
                evidence_grades=evidence_grades,
                limit=limit,
            )
        except Exception as exc:
            raise _translate(exc) from exc

    @server.tool(structured_output=True)
    def investigate_candidate(
        question: Annotated[str, Field(min_length=1, max_length=2000)],
        top_k_per_question: Annotated[int, Field(ge=1, le=10)] = 4,
        max_subquestions: Annotated[int, Field(ge=1, le=10)] = 6,
        doc_types: Annotated[list[str] | None, Field(max_length=20)] = None,
        evidence_grades: Annotated[list[str] | None, Field(max_length=20)] = None,
        claim_statuses: Annotated[list[str] | None, Field(max_length=20)] = None,
        technologies: Annotated[list[str] | None, Field(max_length=20)] = None,
        tags: Annotated[list[str] | None, Field(max_length=20)] = None,
    ) -> InvestigationOutput:
        """Run the multi-step research agent against a question or job description.

        Returns an extractive answer, citations, selected and rejected evidence,
        evidence-sufficiency assessment, and the complete research trace.
        """
        try:
            return tools.investigate_candidate(
                question=question,
                top_k_per_question=top_k_per_question,
                max_subquestions=max_subquestions,
                filters=KnowledgeFilters(
                    doc_types=doc_types,
                    evidence_grades=evidence_grades,
                    claim_statuses=claim_statuses,
                    technologies=technologies,
                    tags=tags,
                ),
            )
        except Exception as exc:
            raise _translate(exc) from exc

    @server.tool(structured_output=True)
    def list_projects(
        query: Annotated[str | None, Field(max_length=200)] = None,
    ) -> ProjectCatalogOutput:
        """Return the public project catalog, optionally filtered by a text query.

        The filter matches project ID, title, sections, technology and tag metadata.
        """
        try:
            return tools.list_projects(query=query)
        except Exception as exc:
            raise _translate(exc) from exc

    @server.tool(structured_output=True)
    def get_professional_profile() -> ProfessionalProfileOutput:
        """Return a structured profile built only from public knowledge records.

        Includes documented experience, education, projects, technical records,
        narrative records, public work, technologies, tags and public links. It does
        not generate a biography or treat technology tags as proof of expertise.
        """
        try:
            return tools.get_professional_profile()
        except Exception as exc:
            raise _translate(exc) from exc

    return server


def main() -> None:
    """Run the MCP server on stdio for MCP-compatible clients."""
    build_server().run(transport="stdio")


if __name__ == "__main__":
    main()
