"""Cross-encoder reranking.

Why a cross-encoder after hybrid retrieval: bi-encoder similarity and BM25 score the
query and chunk separately or with bag-of-words assumptions. A cross-encoder reads the
pair together and is better at rejecting a chunk that shares terms but not meaning.
It is slower, so it only sees the fused candidate head (``RERANK_CANDIDATES``).

Reranking is optional: the model is a heavy dependency. When disabled, the retriever
keeps fused scores and marks ``score_type`` accordingly. ``NoopReranker`` exists so the
stage is explicit and testable without downloading a model.
"""

from __future__ import annotations

from typing import Protocol

from ..config import Settings
from .types import RankedChunk


class Reranker(Protocol):
    model: str

    def rerank(self, query: str, chunks: list[RankedChunk]) -> list[RankedChunk]: ...


class NoopReranker:
    model = "none"

    def rerank(self, query: str, chunks: list[RankedChunk]) -> list[RankedChunk]:
        return list(chunks)


class CrossEncoderReranker:
    def __init__(self, model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2") -> None:
        self.model = model
        self._encoder = None

    def _load(self):
        if self._encoder is None:
            try:
                from sentence_transformers import CrossEncoder
            except ImportError as exc:  # pragma: no cover - optional dependency
                raise RuntimeError(
                    "RERANK_ENABLED needs sentence-transformers installed "
                    "(pip install 'searchme-kb[embeddings]')"
                ) from exc
            self._encoder = CrossEncoder(self.model)
        return self._encoder

    def rerank(self, query: str, chunks: list[RankedChunk]) -> list[RankedChunk]:
        if not chunks:
            return []
        encoder = self._load()
        scores = encoder.predict([[query, chunk.record.text] for chunk in chunks])
        ranked: list[RankedChunk] = []
        for chunk, score in zip(chunks, scores):
            chunk.rerank_score = float(score)
            ranked.append(chunk)
        ranked.sort(key=lambda chunk: (-chunk.score, chunk.record.chunk_id))
        return ranked


def build_reranker(settings: Settings) -> Reranker:
    if not settings.rerank_enabled:
        return NoopReranker()
    return CrossEncoderReranker(settings.rerank_model)
