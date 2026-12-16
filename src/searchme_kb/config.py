"""Settings resolvable from environment variables and CLI flags."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:  # pragma: no cover - config error path
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc


@dataclass
class Settings:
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
        )
