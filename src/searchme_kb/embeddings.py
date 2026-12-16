"""Embedders. The default is deterministic and dependency-free so tests stay offline."""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol

from .config import Settings

_TOKEN = re.compile(r"[a-z0-9]+")


DEFAULT_SEMANTIC_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
SENTENCE_TRANSFORMER_PROVIDERS = {"sentence-transformers", "sentence_transformers", "st"}

# Short names accepted in EMBEDDING_MODEL. Anything else is passed to sentence-transformers
# unchanged, so any local path or Hugging Face model id works.
MODEL_ALIASES = {
    "all-minilm-l6-v2": "sentence-transformers/all-MiniLM-L6-v2",
    "all-minilm-l12-v2": "sentence-transformers/all-MiniLM-L12-v2",
    "all-mpnet-base-v2": "sentence-transformers/all-mpnet-base-v2",
}


class EmbeddingUnavailable(RuntimeError):
    """The configured embedding model could not be loaded or run."""


def resolve_model_name(name: str) -> str:
    """Expand a short model name to its Hugging Face id. Empty means the default model."""
    cleaned = (name or "").strip()
    if not cleaned or cleaned.lower().startswith("hashing"):
        return DEFAULT_SEMANTIC_MODEL
    return MODEL_ALIASES.get(cleaned.lower(), cleaned)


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

    provider = "sentence-transformers"

    def __init__(self, model: str = DEFAULT_SEMANTIC_MODEL) -> None:
        self.model = resolve_model_name(model)
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingUnavailable(
                "sentence-transformers is not installed; pip install 'searchme-kb[embeddings]'"
            ) from exc
        try:
            self._encoder = SentenceTransformer(self.model)
        except Exception as exc:  # download, disk or memory problems
            raise EmbeddingUnavailable(
                f"could not load embedding model '{self.model}': {type(exc).__name__}"
            ) from exc
        getter = getattr(self._encoder, "get_embedding_dimension", None) or getattr(
            self._encoder, "get_sentence_embedding_dimension"
        )
        self.dim = int(getter())

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self._encoder.encode(
            texts, normalize_embeddings=True, batch_size=32, show_progress_bar=False
        )
        return [list(map(float, vector)) for vector in vectors]


class UnavailableEmbedder:
    """Placeholder when the semantic model cannot load.

    Search degrades to lexical (BM25) retrieval. Indexing refuses to run, so a failed model
    load can never rewrite the vector store with bad vectors.
    """

    dim = 0

    def __init__(self, model: str, reason: str) -> None:
        self.model = model
        self.unavailable_reason = reason

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise EmbeddingUnavailable(self.unavailable_reason)


def build_embedder(settings: Settings) -> Embedder:
    provider = settings.embedding_provider
    if provider == "hashing":
        return HashingEmbedder(dim=settings.embedding_dim, model=settings.embedding_model)
    if provider in SENTENCE_TRANSFORMER_PROVIDERS:
        return SentenceTransformerEmbedder(model=settings.embedding_model)
    raise ValueError(f"unknown EMBEDDING_PROVIDER {provider!r}")


def build_embedder_or_fallback(settings: Settings) -> Embedder:
    """Like ``build_embedder`` but never raises for a semantic model that will not load.

    The API uses this so a missing model degrades search to lexical retrieval instead of
    taking the whole service down.
    """
    try:
        return build_embedder(settings)
    except EmbeddingUnavailable as exc:
        return UnavailableEmbedder(resolve_model_name(settings.embedding_model), str(exc))


def embedding_text(title: str, section_path: str, text: str) -> str:
    """Text handed to the embedder: the chunk with its document and section context."""
    return f"{title} — {section_path}\n{text}"
