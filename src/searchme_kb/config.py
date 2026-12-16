"""Settings resolvable from environment variables and CLI flags.

Every secret is read here, server-side only. Nothing in this module is serialized into
API responses; health and model metadata expose provider and model names, never keys.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

_TRUE = {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:  # pragma: no cover - config error path
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc


def _float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:  # pragma: no cover - config error path
        raise ValueError(f"{name} must be a number, got {raw!r}") from exc


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in _TRUE


@dataclass
class Settings:
    # Storage and ingestion
    qdrant_url: str = ""
    qdrant_api_key: str = ""
    collection: str = "search_me_chunks"
    embedding_provider: str = "hashing"
    embedding_model: str = "hashing-256"
    embedding_dim: int = 256
    ledger_path: Path = Path("data/state.sqlite3")
    batch_size: int = 64
    chunk_max_chars: int = 1000
    chunk_min_chars: int = 200
    knowledge_dir: str = "knowledge"

    # Retrieval
    top_k: int = 8
    dense_limit: int = 30
    sparse_limit: int = 30
    rrf_k: int = 60
    dense_weight: float = 1.0
    sparse_weight: float = 1.0
    query_rewrite_enabled: bool = False
    query_rewrite_weight: float = 0.5
    query_rewrite_max_queries: int = 2
    rerank_enabled: bool = False
    rerank_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    rerank_candidates: int = 30
    context_max_tokens: int = 3000
    context_max_chunks: int = 6
    context_per_doc_limit: int = 3
    token_estimate_chars_per_token: int = 4
    min_term_coverage: float = 0.2
    partial_term_coverage: float = 0.6
    min_citation_overlap: float = 0.0
    allow_private: bool = False

    # Answer generation
    # "ollama" (local, no key) or "openai_compatible" ("openai-compatible" also accepted).
    llm_provider: str = "openai_compatible"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 30.0
    llm_temperature: float = 0.0
    llm_max_tokens: int = 700

    # API
    ingest_token: str = ""
    cors_origins: tuple[str, ...] = ()

    # Deployment, protection and observability
    environment: str = "development"
    log_level: str = "INFO"
    log_json: bool = False
    enable_docs: bool = True
    auto_ingest_on_startup: bool = False
    metrics_token: str = ""
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 120
    rate_limit_expensive_per_minute: int = 20
    max_request_bytes: int = 16384
    trust_proxy_headers: bool = False
    # Hashing vectors are lexical, not semantic. Production refuses them unless acknowledged.
    allow_hashing_embeddings: bool = False
    # On an embedding-model mismatch, drop and rebuild the collection during startup sync.
    # Safe only because Qdrant is derived from Git. Off by default.
    auto_reindex_on_mismatch: bool = False

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() == "production"

    def production_problems(self) -> list[str]:
        """Configuration mistakes that must stop a public deployment from starting.

        Messages name variables only; they never include values, so they are safe to log.
        """
        problems: list[str] = []
        if not self.cors_origins:
            problems.append("CORS_ORIGINS must list the frontend origin(s) in production")
        for origin in self.cors_origins:
            if origin == "*":
                problems.append("CORS_ORIGINS must not contain '*' in production")
            elif not origin.startswith("https://") and not origin.startswith(
                ("http://localhost", "http://127.0.0.1")
            ):
                problems.append("CORS_ORIGINS entries must use https:// in production")
            elif origin.endswith("/") or "/" in origin.split("://", 1)[-1]:
                problems.append(
                    "CORS_ORIGINS entries must be bare origins without a path "
                    "(for example https://user.github.io, not .../repo/)"
                )
        if not self.qdrant_url:
            problems.append("QDRANT_URL must be set so vector storage is persistent")
        if (
            self.embedding_provider.strip().lower() == "hashing"
            and not self.allow_hashing_embeddings
        ):
            problems.append(
                "EMBEDDING_PROVIDER=hashing is lexical only; use sentence-transformers, "
                "or set ALLOW_HASHING_EMBEDDINGS=true to accept lexical-only vectors"
            )
        if self.allow_private:
            problems.append("ALLOW_PRIVATE_DOCUMENTS must be false on a public API")
        if not self.ingest_token:
            problems.append("INGEST_TOKEN must be set (the ingest endpoint is admin-only)")
        elif len(self.ingest_token) < 24:
            problems.append("INGEST_TOKEN must be at least 24 characters")
        if self.metrics_token and len(self.metrics_token) < 24:
            problems.append("METRICS_TOKEN must be at least 24 characters when set")
        return sorted(set(problems))

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            qdrant_url=os.environ.get("QDRANT_URL", ""),
            qdrant_api_key=os.environ.get("QDRANT_API_KEY", ""),
            collection=os.environ.get("QDRANT_COLLECTION", "search_me_chunks"),
            embedding_provider=os.environ.get("EMBEDDING_PROVIDER", "hashing"),
            embedding_model=os.environ.get("EMBEDDING_MODEL", "hashing-256"),
            embedding_dim=_int("EMBEDDING_DIM", 256),
            ledger_path=Path(os.environ.get("LEDGER_PATH", "data/state.sqlite3")),
            batch_size=_int("BATCH_SIZE", 64),
            chunk_max_chars=_int("CHUNK_MAX_CHARS", 1000),
            chunk_min_chars=_int("CHUNK_MIN_CHARS", 200),
            knowledge_dir=os.environ.get("KNOWLEDGE_DIR", "knowledge"),
            top_k=_int("RETRIEVAL_TOP_K", 8),
            dense_limit=_int("DENSE_LIMIT", 30),
            sparse_limit=_int("SPARSE_LIMIT", 30),
            rrf_k=_int("RRF_K", 60),
            dense_weight=_float("DENSE_WEIGHT", 1.0),
            sparse_weight=_float("SPARSE_WEIGHT", 1.0),
            query_rewrite_enabled=_bool("QUERY_REWRITE_ENABLED", False),
            query_rewrite_weight=_float("QUERY_REWRITE_WEIGHT", 0.5),
            query_rewrite_max_queries=_int("QUERY_REWRITE_MAX_QUERIES", 2),
            rerank_enabled=_bool("RERANK_ENABLED", False),
            rerank_model=os.environ.get(
                "RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"
            ),
            rerank_candidates=_int("RERANK_CANDIDATES", 30),
            context_max_tokens=_int("CONTEXT_MAX_TOKENS", 3000),
            context_max_chunks=_int("CONTEXT_MAX_CHUNKS", 6),
            context_per_doc_limit=_int("CONTEXT_PER_DOC_LIMIT", 3),
            token_estimate_chars_per_token=_int("TOKEN_ESTIMATE_CHARS_PER_TOKEN", 4),
            min_term_coverage=_float("MIN_TERM_COVERAGE", 0.2),
            partial_term_coverage=_float("PARTIAL_TERM_COVERAGE", 0.6),
            min_citation_overlap=_float("MIN_CITATION_OVERLAP", 0.0),
            allow_private=_bool("ALLOW_PRIVATE_DOCUMENTS", False),
            llm_provider=os.environ.get("LLM_PROVIDER", "openai_compatible"),
            ollama_base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
            ollama_model=os.environ.get("OLLAMA_MODEL", "qwen2.5:7b"),
            llm_base_url=os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1"),
            llm_api_key=os.environ.get("LLM_API_KEY", ""),
            llm_model=os.environ.get("LLM_MODEL", "gpt-4o-mini"),
            llm_timeout_seconds=_float("LLM_TIMEOUT_SECONDS", 30.0),
            llm_temperature=_float("LLM_TEMPERATURE", 0.0),
            llm_max_tokens=_int("LLM_MAX_TOKENS", 700),
            ingest_token=os.environ.get("INGEST_TOKEN", ""),
            cors_origins=tuple(
                item.strip()
                for item in os.environ.get("CORS_ORIGINS", "").split(",")
                if item.strip()
            ),
            environment=os.environ.get("APP_ENV", "development"),
            log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
            log_json=_bool("LOG_JSON", False),
            enable_docs=_bool("ENABLE_DOCS", True),
            auto_ingest_on_startup=_bool("AUTO_INGEST_ON_STARTUP", False),
            metrics_token=os.environ.get("METRICS_TOKEN", ""),
            rate_limit_enabled=_bool("RATE_LIMIT_ENABLED", True),
            rate_limit_per_minute=_int("RATE_LIMIT_PER_MINUTE", 120),
            rate_limit_expensive_per_minute=_int("RATE_LIMIT_EXPENSIVE_PER_MINUTE", 20),
            max_request_bytes=_int("MAX_REQUEST_BYTES", 16384),
            trust_proxy_headers=_bool("TRUST_PROXY_HEADERS", False),
            allow_hashing_embeddings=_bool("ALLOW_HASHING_EMBEDDINGS", False),
            auto_reindex_on_mismatch=_bool("AUTO_REINDEX_ON_MISMATCH", False),
        )
