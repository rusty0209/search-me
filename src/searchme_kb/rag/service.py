"""Retrieval and answer services.

The retrieval object and the answer object are separate so each can be tested without
the other. ``HybridRetriever`` knows nothing about generation; ``AnswerService`` takes
retrieval output and a ``LLMClient``. FastAPI is not imported here.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from ..config import Settings
from ..embeddings import Embedder
from ..ledger import Ledger
from ..pipeline import ingest as ingest_documents
from ..store import VectorStore
from .bm25 import BM25Index
from .context import select_context
from .fusion import RankedList, reciprocal_rank_fusion
from .grounding import (
    INSUFFICIENT_ANSWER,
    EvidenceAssessment,
    assess_evidence,
    ground_answer,
    is_insufficient_response,
)
from .llm import LLMClient, QueryRewriter, build_llm, build_rewriter
from .prompts import build_answer_prompt
from .repository import ChunkRepository, StoreChunkRepository
from .rerank import Reranker, build_reranker
from .text import content_tokens, normalize_query
from .types import RankedChunk, RetrievalFilters

MAX_TOP_K = 50


@dataclass
class SearchOutcome:
    chunks: list[RankedChunk] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class HybridRetriever:
    def __init__(
        self,
        settings: Settings,
        repository: ChunkRepository,
        embedder: Embedder,
        reranker: Reranker,
        bm25_provider,
        rewriter: QueryRewriter,
        dense_guard=None,
    ) -> None:
        self.settings = settings
        self.repository = repository
        # Returns a reason string when dense retrieval must not be used (for example an
        # embedding-model mismatch), else None. Retrieval then falls back to BM25.
        self.dense_guard = dense_guard
        self.embedder = embedder
        self.reranker = reranker
        self.bm25_provider = bm25_provider
        self.rewriter = rewriter

    def effective_filters(self, filters: RetrievalFilters | None) -> RetrievalFilters:
        filters = filters or RetrievalFilters()
        if not self.settings.allow_private:
            return filters.with_visibility(("public",))
        return filters

    def search(
        self,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        top_k: int | None = None,
        rewrite: bool | None = None,
        rerank: bool | None = None,
        mode: str = "hybrid",
    ) -> SearchOutcome:
        if mode not in {"hybrid", "semantic", "keyword"}:
            raise ValueError("mode must be one of: hybrid, semantic, keyword")
        started = time.perf_counter()
        normalized = normalize_query(query)
        if not normalized:
            raise ValueError("query is empty after normalization")
        effective = self.effective_filters(filters)
        limit = max(1, min(top_k or self.settings.top_k, MAX_TOP_K))
        errors: list[dict[str, str]] = []
        dense_enabled = mode in {"hybrid", "semantic"}
        sparse_enabled = mode in {"hybrid", "keyword"}
        fallback_reason: str | None = None
        if dense_enabled and self.dense_guard is not None:
            try:
                fallback_reason = self.dense_guard()
            except Exception as exc:  # a failing check must not break search
                fallback_reason = f"embedding compatibility check failed: {type(exc).__name__}"
            if fallback_reason:
                dense_enabled = False
                sparse_enabled = True
                errors.append({"stage": "dense", "error": fallback_reason})

        queries = [normalized]
        rewrite_enabled = (
            self.settings.query_rewrite_enabled if rewrite is None else bool(rewrite)
        ) and self.settings.query_rewrite_enabled
        if rewrite_enabled:
            try:
                queries.extend(self.rewriter.rewrite(normalized))
            except Exception as exc:  # external service; retrieval proceeds without it
                errors.append({"stage": "rewrite", "error": str(exc)[:300]})
        queries = list(dict.fromkeys(queries))

        bm25 = None
        ranked_lists: list[RankedList] = []
        dense_hits = 0
        sparse_hits = 0
        for position, current_query in enumerate(queries):
            query_weight = 1.0 if position == 0 else self.settings.query_rewrite_weight
            if dense_enabled:
                try:
                    vector = self.embedder.embed([current_query])[0]
                    dense = self.repository.dense_search(
                        vector, limit=self.settings.dense_limit, filters=effective
                    )
                except Exception as exc:
                    # Model or vector-store failure: keep serving with BM25 only.
                    fallback_reason = f"dense retrieval failed ({type(exc).__name__}); using lexical search"
                    errors.append({"stage": "dense", "error": fallback_reason})
                    dense_enabled = False
                    sparse_enabled = True
                    ranked_lists = [r for r in ranked_lists if not r.source.startswith("dense")]
                    dense_hits = 0
                    # Rebuild earlier queries' sparse lists are already present; add any missing.
                    for earlier, earlier_query in enumerate(queries[:position]):
                        if not any(r.source == f"sparse:q{earlier}" for r in ranked_lists):
                            bm25 = bm25 or self.bm25_provider()
                            earlier_hits = bm25.search(
                                earlier_query,
                                limit=self.settings.sparse_limit,
                                predicate=effective.matches,
                            )
                            sparse_hits += len(earlier_hits)
                            ranked_lists.append(
                                RankedList(
                                    source=f"sparse:q{earlier}",
                                    hits=earlier_hits,
                                    weight=self.settings.sparse_weight
                                    * (1.0 if earlier == 0 else self.settings.query_rewrite_weight),
                                )
                            )
                else:
                    dense_hits += len(dense)
                    ranked_lists.append(
                        RankedList(
                            source=f"dense:q{position}",
                            hits=dense,
                            weight=self.settings.dense_weight * query_weight,
                        )
                    )
            if sparse_enabled:
                bm25 = bm25 or self.bm25_provider()
                sparse = bm25.search(
                    current_query,
                    limit=self.settings.sparse_limit,
                    predicate=effective.matches,
                )
                sparse_hits += len(sparse)
                ranked_lists.append(
                    RankedList(
                        source=f"sparse:q{position}",
                        hits=sparse,
                        weight=self.settings.sparse_weight * query_weight,
                    )
                )

        fused = reciprocal_rank_fusion(ranked_lists, k=self.settings.rrf_k)
        rerank_enabled = (
            self.settings.rerank_enabled if rerank is None else bool(rerank)
        ) and self.settings.rerank_enabled
        reranked_count = 0
        if rerank_enabled and fused:
            candidates = fused[: max(1, self.settings.rerank_candidates)]
            try:
                reranked = self.reranker.rerank(normalized, candidates)
                fused = reranked or candidates
                reranked_count = len(fused)
            except Exception as exc:  # missing model or runtime failure: keep fusion
                errors.append({"stage": "rerank", "error": str(exc)[:300]})
                fused = candidates
        results = fused[:limit]

        elapsed = round((time.perf_counter() - started) * 1000, 2)
        metadata = {
            "query": query,
            "normalized_query": normalized,
            "rewritten_queries": queries[1:],
            "filters": effective.as_dict(),
            "mode": mode,
            "params": {
                "mode": mode,
                "top_k": limit,
                "dense_limit": self.settings.dense_limit,
                "sparse_limit": self.settings.sparse_limit,
                "rrf_k": self.settings.rrf_k,
                "dense_weight": self.settings.dense_weight,
                "sparse_weight": self.settings.sparse_weight,
                "rewrite_enabled": rewrite_enabled,
                "rewrite_weight": self.settings.query_rewrite_weight,
                "rerank_enabled": rerank_enabled,
                "rerank_candidates": self.settings.rerank_candidates,
            },
            "stage_counts": {
                "dense_hits": dense_hits,
                "sparse_hits": sparse_hits,
                "fused_candidates": len(fused),
                "reranked": reranked_count,
                "returned": len(results),
            },
            "stage_timings_ms": {"retrieval": elapsed},
            "retrieval_strategy": (
                "lexical_fallback"
                if fallback_reason
                else {"hybrid": "hybrid_rrf", "semantic": "dense", "keyword": "bm25"}[mode]
            ),
            "fallback_reason": fallback_reason,
            "fusion": (
                "weighted_reciprocal_rank_fusion"
                if dense_enabled and sparse_enabled
                else "single_retriever_reciprocal_rank_fusion"
            ),
            "sparse_index": bm25.stats() if bm25 is not None else None,
            "embedding_model": self.embedder.model if not fallback_reason else None,
            "reranker_model": self.settings.rerank_model if rerank_enabled else None,
            "rewrite_model": self.rewriter.model if rewrite_enabled else None,
            "errors": errors,
        }
        return SearchOutcome(chunks=results, metadata=metadata)


class AnswerService:
    def __init__(
        self,
        settings: Settings,
        retriever: HybridRetriever,
        llm: LLMClient,
        *,
        embedder_model: str,
        reranker_model: str | None,
        rewriter_model: str | None,
    ) -> None:
        self.settings = settings
        self.retriever = retriever
        self.llm = llm
        self.embedder_model = embedder_model
        self.reranker_model = reranker_model
        self.rewriter_model = rewriter_model

    def _model_info(self) -> dict[str, Any]:
        return {
            "answer_provider": getattr(self.llm, "provider", None),
            "answer_model": None,
            "configured_answer_model": getattr(self.llm, "model", None),
            "embedding_model": self.embedder_model,
            "reranker_model": self.reranker_model if self.settings.rerank_enabled else None,
            "rewrite_model": self.rewriter_model if self.settings.query_rewrite_enabled else None,
            "retrieval_method": "hybrid_dense_bm25_weighted_rrf",
            "usage": {},
        }

    def ask(
        self,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        top_k: int | None = None,
        rewrite: bool | None = None,
        rerank: bool | None = None,
    ) -> dict[str, Any]:
        outcome = self.retriever.search(
            query, filters=filters, top_k=top_k, rewrite=rewrite, rerank=rerank
        )
        selection = select_context(
            outcome.chunks,
            max_chunks=self.settings.context_max_chunks,
            max_tokens=self.settings.context_max_tokens,
            per_doc_limit=self.settings.context_per_doc_limit,
            chars_per_token=self.settings.token_estimate_chars_per_token,
        )
        metadata = outcome.metadata
        metadata["stage_counts"]["context_chunks"] = len(selection.chunks)
        metadata["context_selection"] = {
            **selection.as_dict(),
            "max_chunks": self.settings.context_max_chunks,
            "max_tokens": self.settings.context_max_tokens,
            "per_doc_limit": self.settings.context_per_doc_limit,
            "token_estimate_chars_per_token": self.settings.token_estimate_chars_per_token,
            "token_count_is_estimated": True,
        }
        retrieved = [
            entry.as_dict(rank=position)
            for position, entry in enumerate(selection.chunks, start=1)
        ]
        assessment = assess_evidence(
            metadata["normalized_query"],
            [entry.text for entry in selection.chunks],
            query_terms=content_tokens(metadata["normalized_query"]),
            min_term_coverage=self.settings.min_term_coverage,
            partial_term_coverage=self.settings.partial_term_coverage,
        )
        model_info = self._model_info()

        if assessment.level == "insufficient" or not selection.chunks:
            return self._payload(
                status="insufficient_evidence",
                answer=INSUFFICIENT_ANSWER,
                citations=[],
                retrieved=retrieved,
                metadata=metadata,
                assessment=assessment,
                model=model_info,
                grounding={
                    "status": "insufficient_evidence",
                    "reason": "evidence_gate",
                    "limitations": "No answer was generated because evidence sufficiency was insufficient.",
                },
            )

        system, user = build_answer_prompt(
            query, selection.chunks, sufficiency_level=assessment.level
        )
        response = self.llm.complete(
            system=system,
            user=user,
            temperature=self.settings.llm_temperature,
            max_tokens=self.settings.llm_max_tokens,
        )
        model_info["answer_model"] = response.model
        model_info["answer_provider"] = response.provider
        model_info["usage"] = dict(response.usage)

        if is_insufficient_response(response.text):
            assessment_dict = assessment.as_dict()
            assessment_dict["level"] = "insufficient"
            assessment_dict["sufficient"] = False
            assessment_dict["reasons"] = [
                *assessment_dict["reasons"],
                "answer_model_reported_insufficient_evidence",
            ]
            return self._payload(
                status="insufficient_evidence",
                answer=INSUFFICIENT_ANSWER,
                citations=[],
                retrieved=retrieved,
                metadata=metadata,
                assessment=assessment,
                model=model_info,
                grounding={
                    "status": "insufficient_evidence",
                    "reason": "model_reported_insufficient_evidence",
                    "limitations": "The answer model reported that the context was insufficient.",
                },
                assessment_override=assessment_dict,
            )

        grounded = ground_answer(
            response.text,
            {entry.record.chunk_id: entry for entry in selection.chunks},
            min_citation_overlap=self.settings.min_citation_overlap,
        )
        status = "answered" if grounded.status == "answered" else "withheld_unverified"
        return self._payload(
            status=status,
            answer=grounded.answer,
            citations=grounded.citations,
            retrieved=retrieved,
            metadata=metadata,
            assessment=assessment,
            model=model_info,
            grounding=grounded.grounding,
        )

    def _payload(
        self,
        *,
        status: str,
        answer: str,
        citations: list[dict[str, Any]],
        retrieved: list[dict[str, Any]],
        metadata: dict[str, Any],
        assessment: EvidenceAssessment,
        model: dict[str, Any],
        grounding: dict[str, Any],
        assessment_override: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return {
            "status": status,
            "answer": answer,
            "citations": citations,
            "retrieved_chunks": retrieved,
            "retrieval_metadata": metadata,
            "evidence_sufficiency": assessment_override or assessment.as_dict(),
            "model": model,
            "grounding": grounding,
        }


class RAGService:
    """Application service shared by the API and tests."""

    def __init__(
        self,
        settings: Settings,
        store: VectorStore,
        embedder: Embedder,
        *,
        repository: ChunkRepository | None = None,
        reranker: Reranker | None = None,
        llm: LLMClient | None = None,
        rewriter: QueryRewriter | None = None,
        knowledge_dir: str | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.embedder = embedder
        self.knowledge_dir = knowledge_dir or settings.knowledge_dir
        self.repository = repository or StoreChunkRepository(store)
        self.llm = llm or build_llm(settings)
        self.reranker = reranker or build_reranker(settings)
        self.rewriter = rewriter or build_rewriter(settings, self.llm)
        self.retriever = HybridRetriever(
            settings,
            self.repository,
            embedder,
            self.reranker,
            self._bm25,
            self.rewriter,
            dense_guard=self._dense_guard,
        )
        self.answerer = AnswerService(
            settings,
            self.retriever,
            self.llm,
            embedder_model=embedder.model,
            reranker_model=self.reranker.model,
            rewriter_model=self.rewriter.model,
        )
        self._bm25_index: BM25Index | None = None

    def _bm25(self) -> BM25Index:
        if self._bm25_index is None:
            self._bm25_index = BM25Index.build(self.repository.all_chunks())
        return self._bm25_index

    def invalidate(self) -> None:
        self._bm25_index = None
        self._embedding_cache = None

    def embedding_status(self, *, max_age: float = 30.0) -> dict[str, Any]:
        """Active embedding model versus the one the collection was built with.

        ``reindex_required`` is true when they differ. Dense retrieval is then disabled and
        search continues with BM25 until a reindex. Cached so health checks stay cheap.
        """
        now = time.monotonic()
        cached = getattr(self, "_embedding_cache", None)
        if cached and now - cached[0] < max_age:
            return dict(cached[1])
        reason = getattr(self.embedder, "unavailable_reason", None)
        report: dict[str, Any] = {
            "provider": self.settings.embedding_provider,
            "model": self.embedder.model,
            "dimensions": self.embedder.dim or None,
            "semantic": self.settings.embedding_provider.strip().lower() != "hashing",
            "available": reason is None,
            "compatible": None,
            "reindex_required": False,
            "detail": "ok",
        }
        if reason:
            report["detail"] = "embedding model could not be loaded; using lexical search"
            report["reason"] = reason
        else:
            try:
                problem = self.store.compatibility(self.embedder.dim, self.embedder.model)
            except Exception as exc:
                report["detail"] = f"could not check the collection: {type(exc).__name__}"
            else:
                report["compatible"] = problem is None
                if problem:
                    report["reindex_required"] = True
                    report["detail"] = "reindex required; using lexical search until then"
                    report["reason"] = problem
        self._embedding_cache = (now, report)
        return dict(report)

    def _dense_guard(self) -> str | None:
        status = self.embedding_status()
        if not status["available"]:
            return f"embedding model unavailable: {status.get('reason', '')}".strip()
        if status["reindex_required"]:
            return f"embedding mismatch: {status['reason']}. Using lexical search; reindex required"
        return None

    def search(
        self,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        top_k: int | None = None,
        rewrite: bool | None = None,
        rerank: bool | None = None,
        mode: str = "hybrid",
    ) -> dict[str, Any]:
        outcome = self.retriever.search(
            query,
            filters=filters,
            top_k=top_k,
            rewrite=rewrite,
            rerank=rerank,
            mode=mode,
        )
        return {
            "query": query,
            "results": [
                chunk.as_dict(rank=position)
                for position, chunk in enumerate(outcome.chunks, start=1)
            ],
            "retrieval_metadata": outcome.metadata,
        }

    def ask(self, query: str, **kwargs: Any) -> dict[str, Any]:
        return self.answerer.ask(query, **kwargs)

    def ingest(
        self,
        *,
        prune: bool = False,
        dry_run: bool = False,
        include_private: bool = False,
        authoritative: bool = False,
        reset: bool = False,
    ) -> dict[str, Any]:
        self.settings.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with Ledger(self.settings.ledger_path) as ledger:
            result = ingest_documents(
                self.knowledge_dir,
                store=self.store,
                ledger=ledger,
                settings=self.settings,
                prune=prune,
                dry_run=dry_run,
                include_private=include_private,
                authoritative=authoritative,
                reset=reset,
                embedder=self.embedder,
            )
            if not dry_run:
                run_id = ledger.start_run("api_ingest")
                ledger.finish_run(run_id, result.stats.as_dict())
        if not dry_run:
            self.invalidate()
        payload = result.as_dict()
        payload.update({"mode": "api_ingest", "dry_run": dry_run})
        return payload

    def _document_groups(
        self, filters: RetrievalFilters
    ) -> dict[str, dict[str, Any]]:
        documents: dict[str, dict[str, Any]] = {}
        for record in self.repository.all_chunks(filters):
            document = documents.get(record.doc_id)
            if document is None:
                document = {
                    "doc_id": record.doc_id,
                    "title": record.title,
                    "doc_type": record.doc_type,
                    "evidence_grade": record.evidence_grade,
                    "claim_status": record.claim_status,
                    "version": record.version,
                    "updated_at": record.updated_at,
                    "source_path": record.source_path,
                    "source_url": record.source_url,
                    "urls": list(record.urls),
                    "technologies": sorted(record.technologies),
                    "tags": sorted(record.tags),
                    "chunk_count": 0,
                    "sections": [],
                }
                documents[record.doc_id] = document
            document["chunk_count"] += 1
            if record.section_path and record.section_path not in document["sections"]:
                document["sections"].append(record.section_path)
        for document in documents.values():
            document["sections"].sort()
        return documents

    def sources(self) -> list[dict[str, Any]]:
        filters = RetrievalFilters(visibilities=("public",))
        documents = self._document_groups(filters)
        return [documents[doc_id] for doc_id in sorted(documents)]

    def projects(self) -> list[dict[str, Any]]:
        filters = RetrievalFilters(doc_types=("project",), visibilities=("public",))
        documents = self._document_groups(filters)
        return [documents[doc_id] for doc_id in sorted(documents)]

    def project(self, project_id: str) -> dict[str, Any] | None:
        projects = self.projects()
        matches = [
            project
            for project in projects
            if project["doc_id"] == project_id
            or project["doc_id"].split(".")[-1] == project_id
        ]
        exact = [project for project in matches if project["doc_id"] == project_id]
        if exact:
            chosen = exact[0]
        elif len(matches) == 1:
            chosen = matches[0]
        else:
            return None
        record_filters = RetrievalFilters(
            doc_ids=(chosen["doc_id"],), visibilities=("public",)
        )
        chunks = self.repository.all_chunks(record_filters)
        detail = dict(chosen)
        detail["chunks"] = [record.public_dict() for record in chunks]
        return detail

    def llm_status(self, *, max_age: float = 10.0) -> dict[str, Any]:
        """Configured answer provider and whether it is reachable. Never includes secrets.

        Cached briefly so a public status endpoint cannot be used to hammer the provider.
        """
        now = time.monotonic()
        cached = getattr(self, "_llm_status_cache", None)
        if cached and now - cached[0] < max_age:
            return dict(cached[1])
        probe = getattr(self.llm, "status", None)
        try:
            report = dict(probe()) if callable(probe) else {
                "provider": getattr(self.llm, "provider", None),
                "model": getattr(self.llm, "model", None),
                "configured": True,
                "reachable": None,
                "detail": "provider does not support status checks",
            }
        except Exception:
            report = {"provider": getattr(self.llm, "provider", None),
                      "model": getattr(self.llm, "model", None),
                      "configured": True, "reachable": False, "detail": "status check failed"}
        report["search_available"] = True  # search and retrieval never call the LLM
        self._llm_status_cache = (now, report)
        return dict(report)

    def health(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": "ok",
            "store": {"backend": type(self.store).__name__, "chunks": None},
            "embedding": self.embedding_status(),
            "retrieval": {
                "top_k": self.settings.top_k,
                "dense_limit": self.settings.dense_limit,
                "sparse_limit": self.settings.sparse_limit,
                "rrf_k": self.settings.rrf_k,
                "rerank_enabled": self.settings.rerank_enabled,
                "query_rewrite_enabled": self.settings.query_rewrite_enabled,
            },
            # Configuration only: health never probes the LLM, so it cannot hang on Ollama.
            # Use llm_status() / GET /api/llm/status for reachability.
            "llm": {
                "provider": getattr(self.llm, "provider", None),
                "model": getattr(self.llm, "model", None),
            },
        }
        try:
            payload["store"]["chunks"] = self.store.count()
        except Exception as exc:  # health must report, not raise
            payload["status"] = "degraded"
            payload["store"]["error"] = str(exc)[:300]
        return payload

