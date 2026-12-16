"""Embedders. The default is deterministic and dependency-free so tests stay offline."""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol

from .config import Settings

_TOKEN = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    model: str
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashingEmbedder:
    """Hashed bag-of-words vectors.

    Not a semantic model. It exists so the pipeline, store and tests are exercisable
    without network access or a model download. Real deployments should set
    ``EMBEDDING_PROVIDER=sentence-transformers``.
    """

    def __init__(self, dim: int = 256, model: str = "hashing-256") -> None:
        if dim <= 0:
            raise ValueError("dim must be positive")
        self.dim = dim
        self.model = model

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for token in _TOKEN.findall(text.lower()):
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0.0:
            vector[0] = 1.0
            return vector
        return [value / norm for value in vector]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]


class SentenceTransformerEmbedder:
    """Local sentence-transformers embeddings, imported lazily."""

    def __init__(self, model: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError(
                "EMBEDDING_PROVIDER=sentence-transformers needs sentence-transformers installed"
            ) from exc
        self.model = model
        self._encoder = SentenceTransformer(model)
        self.dim = int(self._encoder.get_sentence_embedding_dimension())

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self._encoder.encode(texts, normalize_embeddings=True, batch_size=32)
        return [list(map(float, vector)) for vector in vectors]


def build_embedder(settings: Settings) -> Embedder:
    provider = settings.embedding_provider
    if provider == "hashing":
        return HashingEmbedder(dim=settings.embedding_dim, model=settings.embedding_model)
    if provider in {"sentence-transformers", "sentence_transformers", "st"}:
        return SentenceTransformerEmbedder(model=settings.embedding_model)
    raise ValueError(f"unknown EMBEDDING_PROVIDER {provider!r}")


def embedding_text(title: str, section_path: str, text: str) -> str:
    """Text handed to the embedder: the chunk with its document and section context."""
    return f"{title} — {section_path}\n{text}"
