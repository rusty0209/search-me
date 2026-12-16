"""FastAPI application factory.

Dependencies are injected so endpoint tests can use an in-memory store, a fake LLM and
a fake reranker without network access. Secrets stay in ``Settings`` on the server.
"""

from __future__ import annotations

import logging
import secrets
import threading
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..agent import InvestigationAgent
from ..config import Settings
from ..embeddings import Embedder, EmbeddingUnavailable, build_embedder_or_fallback
from ..rag.llm import LLMClient, LLMError
from ..rag.rerank import Reranker
from ..rag.service import RAGService
from ..rag.types import RetrievalFilters
from ..store import EmbeddingMismatchError, VectorStore, build_store
from .agent_ui import AGENT_PAGE
from .observability import LOGGER_NAME, Metrics, configure_logging, log_event
from .protection import RequestGuardMiddleware, error_body
from .schemas import (
    PROJECT_ID_PATTERN,
    AgentInvestigateRequest,
    AskRequest,
    IngestRequest,
    SearchRequest,
)

logger = logging.getLogger(LOGGER_NAME)

_STATUS_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    422: "validation_error",
    429: "rate_limited",
    503: "service_unavailable",
}


def _service_error(exc: Exception, *, production: bool = False) -> HTTPException:
    """Map a service exception to a client-safe HTTP error.

    Server-side details are logged, not returned. In production, infrastructure messages
    (which can contain hostnames or URLs) are replaced with a generic message.
    """
    if isinstance(exc, EmbeddingMismatchError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, EmbeddingUnavailable):
        return HTTPException(status_code=503, detail="embedding model is unavailable; see server logs")
    if isinstance(exc, LLMError):
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    logger.exception("service_error")
    if isinstance(exc, RuntimeError):
        detail = "Service temporarily unavailable." if production else str(exc)
        return HTTPException(status_code=503, detail=detail)
    return HTTPException(status_code=500, detail="internal retrieval error")


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or "unknown")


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
    configure_logging(settings.log_level, json_logs=settings.log_json)
    if settings.is_production:
        problems = settings.production_problems()
        if problems:
            # Fail closed: a public API must not start with an unsafe configuration.
            raise RuntimeError("unsafe production configuration: " + "; ".join(problems))
    production = settings.is_production
    metrics = Metrics()
    ingest_lock = threading.Lock()
    if service is None:
        store = store or build_store("qdrant" if settings.qdrant_url else "memory", settings)
        embedder = embedder or build_embedder_or_fallback(settings)
        service = RAGService(
            settings,
            store,
            embedder,
            reranker=reranker,
            llm=llm,
            knowledge_dir=knowledge_dir,
        )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        log_event(
            logger, logging.INFO, "startup",
            environment=settings.environment,
            store=type(service.store).__name__,
            embedding_model=service.embedder.model,
            cors_origins=len(settings.cors_origins),
            rate_limit=settings.rate_limit_enabled,
        )
        sync_thread: threading.Thread | None = None
        if settings.auto_ingest_on_startup:

            def sync() -> None:
                # Runs in the background so the port opens immediately and Render's health
                # check is not blocked. The persistent vector store keeps serving the last
                # synced corpus while this runs. Authoritative mode makes the store mirror
                # the checked-out knowledge directory even though the ledger is ephemeral.
                with ingest_lock:
                    try:
                        try:
                            result = service.ingest(authoritative=True)
                        except EmbeddingMismatchError:
                            if not settings.auto_reindex_on_mismatch:
                                raise
                            log_event(logger, logging.WARNING, "startup_auto_reindex")
                            result = service.ingest(authoritative=True, reset=True)
                        log_event(logger, logging.INFO, "startup_sync_complete", stats=result.get("stats"))
                    except Exception:
                        # Stay up so /health can report degraded instead of crash-looping.
                        logger.exception("startup_sync_failed")

            sync_thread = threading.Thread(target=sync, name="startup-sync", daemon=True)
            sync_thread.start()
        app.state.sync_thread = sync_thread
        yield
        log_event(logger, logging.INFO, "shutdown")

    docs_enabled = settings.enable_docs and not production
    app = FastAPI(
        title="Search Me API",
        version="0.1.0",
        description="Evidence-first hybrid retrieval and grounded answer generation.",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    # Guard first, CORS last: Starlette runs the last-added middleware outermost, so CORS
    # headers are attached to 413/429/500 responses produced by the guard.
    app.add_middleware(
        RequestGuardMiddleware,
        metrics=metrics,
        rate_limit_enabled=settings.rate_limit_enabled,
        rate_limit_per_minute=settings.rate_limit_per_minute,
        rate_limit_expensive_per_minute=settings.rate_limit_expensive_per_minute,
        max_request_bytes=settings.max_request_bytes,
        trust_proxy_headers=settings.trust_proxy_headers,
    )
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Content-Type", "X-Request-ID"],
            expose_headers=["X-Request-ID", "Retry-After"],
            max_age=600,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Report location and rule only. The offending input is never echoed back.
        details = [
            {"field": ".".join(str(part) for part in err.get("loc", ())), "message": err.get("msg", ""), "type": err.get("type", "")}
            for err in exc.errors()
        ][:20]
        body = error_body("validation_error", "Request validation failed.", _request_id(request), fields=details)
        return JSONResponse(status_code=422, content=body)

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _STATUS_CODES.get(exc.status_code, "http_error")
        body = error_body(code, str(exc.detail), _request_id(request))
        return JSONResponse(status_code=exc.status_code, content=body, headers=getattr(exc, "headers", None))

    app.state.settings = settings
    app.state.metrics = metrics
    app.state.service = service
    agent = InvestigationAgent(service, llm=service.llm)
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
            raise _service_error(exc, production=production) from exc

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
            raise _service_error(exc, production=production) from exc

    @app.post("/api/agent/investigate")
    def investigate(request: AgentInvestigateRequest) -> dict[str, Any]:
        try:
            return agent.investigate(
                request.query,
                filters=request.filters.to_filters() if request.filters else None,
                top_k_per_question=request.top_k_per_question,
                max_subquestions=request.max_subquestions,
                synthesize=request.synthesize,
            )
        except Exception as exc:
            raise _service_error(exc, production=production) from exc

    @app.post("/api/ingest")
    def ingest(
        request: IngestRequest | None = None,
        x_ingest_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        if settings.ingest_token and not (
            x_ingest_token
            and secrets.compare_digest(
                x_ingest_token.encode("utf-8"), settings.ingest_token.encode("utf-8")
            )
        ):
            raise HTTPException(status_code=401, detail="invalid or missing ingest token")
        payload = request or IngestRequest()
        if payload.include_private and not settings.allow_private:
            raise HTTPException(
                status_code=400,
                detail="private documents cannot be ingested while ALLOW_PRIVATE_DOCUMENTS is false",
            )
        if not ingest_lock.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="an ingest is already running")
        try:
            log_event(logger, logging.INFO, "ingest_started", prune=payload.prune, dry_run=payload.dry_run)
            return service.ingest(
                prune=payload.prune,
                dry_run=payload.dry_run,
                include_private=payload.include_private,
                reset=payload.reset,
            )
        except Exception as exc:
            raise _service_error(exc, production=production) from exc
        finally:
            ingest_lock.release()

    @app.get("/api/sources")
    def sources() -> dict[str, Any]:
        try:
            items = service.sources()
        except Exception as exc:
            raise _service_error(exc, production=production) from exc
        return {"sources": items, "count": len(items)}

    @app.get("/api/projects")
    def projects() -> dict[str, Any]:
        try:
            items = service.projects()
        except Exception as exc:
            raise _service_error(exc, production=production) from exc
        return {"projects": items, "count": len(items)}

    @app.get("/api/projects/{project_id}")
    def project(project_id: str) -> dict[str, Any]:
        if len(project_id) > 200 or not PROJECT_ID_PATTERN.match(project_id):
            raise HTTPException(status_code=400, detail="invalid project id")
        try:
            item = service.project(project_id)
        except Exception as exc:
            raise _service_error(exc, production=production) from exc
        if item is None:
            raise HTTPException(status_code=404, detail=f"project {project_id!r} not found")
        return item

    @app.get("/agent", response_class=HTMLResponse)
    def agent_page() -> str:
        return AGENT_PAGE

    @app.get("/healthz")
    def liveness() -> dict[str, str]:
        """Process liveness only. It touches no dependency, so it cannot flap with Qdrant."""
        return {"status": "ok"}

    @app.get("/health")
    def health():
        """Readiness: reports 503 when the vector store is unreachable or empty."""
        payload = service.health()
        embedding = payload.get("embedding", {})
        if payload.get("status") == "ok" and (
            embedding.get("reindex_required") or embedding.get("available") is False
        ):
            payload["status"] = "degraded"
        chunks = payload.get("store", {}).get("chunks")
        if payload.get("status") == "ok" and not chunks:
            payload["status"] = "degraded"
            payload["store"]["error"] = "vector store is empty; run ingestion"
        if production:
            # Public callers get status and counts, not infrastructure error strings.
            if "error" in payload.get("store", {}):
                logger.error("health_degraded detail=%s", payload["store"]["error"])
                payload["store"]["error"] = "unavailable"
            payload.pop("retrieval", None)
            payload.get("embedding", {}).pop("reason", None)
            payload.pop("llm", None)
        # Degraded because of the embedding model still serves lexical search, so it stays 200;
        # the body reports `reindex_required`. Only an unusable store is 503.
        unusable = payload.get("status") == "degraded" and "error" in payload.get("store", {})
        status_code = 503 if unusable else 200
        return JSONResponse(status_code=status_code, content=payload)

    @app.get("/api/llm/status")
    def llm_status() -> dict[str, Any]:
        """Answer-model provider and reachability. Search does not depend on it."""
        report = service.llm_status()
        report.pop("api_key_configured", None)
        if production and not report.get("reachable"):
            report["detail"] = "answer model unavailable"
        return report

    @app.get("/api/metrics")
    def metrics_endpoint(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        token = settings.metrics_token
        supplied = (authorization or "").removeprefix("Bearer ").strip()
        # Disabled (404) unless a token is configured; a wrong token is indistinguishable
        # from a missing endpoint for anyone without it.
        if not token or not secrets.compare_digest(supplied.encode(), token.encode()):
            raise HTTPException(status_code=404, detail="Not Found")
        return metrics.snapshot()

    return app
