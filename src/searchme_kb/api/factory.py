"""FastAPI application factory.

Dependencies are injected so endpoint tests can use an in-memory store, a fake LLM and
a fake reranker without network access. Secrets stay in ``Settings`` on the server.
"""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from ..agent import InvestigationAgent
from ..config import Settings
from ..embeddings import Embedder, build_embedder
from ..rag.llm import LLMClient, LLMError
from ..rag.rerank import Reranker
from ..rag.service import RAGService
from ..rag.types import RetrievalFilters
from ..store import VectorStore, build_store
from .agent_ui import AGENT_PAGE
from .schemas import AgentInvestigateRequest, AskRequest, IngestRequest, SearchRequest


def _service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, LLMError):
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, RuntimeError):
        return HTTPException(status_code=503, detail=str(exc))
    return HTTPException(status_code=500, detail="internal retrieval error")


def create_app(
    *,
    settings: Settings | None = None,
    service: RAGService | None = None,
    store: VectorStore | None = None,
    embedder: Embedder | None = None,
    reranker: Reranker | None = None,
    llm: LLMClient | None = None,
    knowledge_dir: str | None = None,
) -> FastAPI:
    if settings is None:
        settings = service.settings if service is not None else Settings.from_env()
    if service is None:
        store = store or build_store("qdrant" if settings.qdrant_url else "memory", settings)
        embedder = embedder or build_embedder(settings)
        service = RAGService(
            settings,
            store,
            embedder,
            reranker=reranker,
            llm=llm,
            knowledge_dir=knowledge_dir,
        )

    app = FastAPI(
        title="Search Me API",
        version="0.1.0",
        description="Evidence-first hybrid retrieval and grounded answer generation.",
    )
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Content-Type"],
            max_age=600,
        )
    app.state.service = service
    agent = InvestigationAgent(service)
    app.state.agent = agent

    def filters_for(request: SearchRequest) -> RetrievalFilters | None:
        return request.filters.to_filters() if request.filters else None

    @app.post("/api/search")
    def search(request: SearchRequest) -> dict[str, Any]:
        try:
            return service.search(
                request.query,
                filters=filters_for(request),
                top_k=request.top_k,
                rewrite=request.rewrite,
                rerank=request.rerank,
            )
        except Exception as exc:  # mapped, never leaked raw
            raise _service_error(exc) from exc

    @app.post("/api/ask")
    def ask(request: AskRequest) -> dict[str, Any]:
        try:
            return service.ask(
                request.query,
                filters=filters_for(request),
                top_k=request.top_k,
                rewrite=request.rewrite,
                rerank=request.rerank,
            )
        except Exception as exc:
            raise _service_error(exc) from exc

    @app.post("/api/agent/investigate")
    def investigate(request: AgentInvestigateRequest) -> dict[str, Any]:
        try:
            return agent.investigate(
                request.query,
                filters=request.filters.to_filters() if request.filters else None,
                top_k_per_question=request.top_k_per_question,
                max_subquestions=request.max_subquestions,
            )
        except Exception as exc:
            raise _service_error(exc) from exc

    @app.post("/api/ingest")
    def ingest(
        request: IngestRequest | None = None,
        x_ingest_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        if settings.ingest_token and not (
            x_ingest_token and secrets.compare_digest(x_ingest_token, settings.ingest_token)
        ):
            raise HTTPException(status_code=401, detail="invalid or missing ingest token")
        payload = request or IngestRequest()
        try:
            return service.ingest(
                prune=payload.prune,
                dry_run=payload.dry_run,
                include_private=payload.include_private,
            )
        except Exception as exc:
            raise _service_error(exc) from exc

    @app.get("/api/sources")
    def sources() -> dict[str, Any]:
        try:
            items = service.sources()
        except Exception as exc:
            raise _service_error(exc) from exc
        return {"sources": items, "count": len(items)}

    @app.get("/api/projects")
    def projects() -> dict[str, Any]:
        try:
            items = service.projects()
        except Exception as exc:
            raise _service_error(exc) from exc
        return {"projects": items, "count": len(items)}

    @app.get("/api/projects/{project_id}")
    def project(project_id: str) -> dict[str, Any]:
        try:
            item = service.project(project_id)
        except Exception as exc:
            raise _service_error(exc) from exc
        if item is None:
            raise HTTPException(status_code=404, detail=f"project {project_id!r} not found")
        return item

    @app.get("/agent", response_class=HTMLResponse)
    def agent_page() -> str:
        return AGENT_PAGE

    @app.get("/health")
    def health():
        from fastapi.responses import JSONResponse

        payload = service.health()
        status_code = 200 if payload.get("status") == "ok" else 503
        return JSONResponse(status_code=status_code, content=payload)

    return app
