"""Rank fusion for dense, sparse and rewrite result lists.

We use weighted reciprocal rank fusion (RRF) instead of adding raw scores. Cosine
similarity, BM25 and cross-encoder scores live on different, non-comparable scales;
RRF combines ranks, so one stage cannot dominate because its numbers happen to be
larger. Weights let an operator bias dense or sparse retrieval without re-scaling.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .types import ChunkRecord, RankedChunk


@dataclass
class RankedList:
    source: str
    hits: list[tuple[ChunkRecord, float]]
    weight: float = 1.0


def reciprocal_rank_fusion(
    lists: list[RankedList],
    *,
    k: int = 60,
    limit: int | None = None,
) -> list[RankedChunk]:
    """Fuse ranked lists. ``k`` damps top-rank dominance (the usual RRF constant)."""
    if k <= 0:
        raise ValueError("rrf k must be positive")
    fused: dict[str, RankedChunk] = {}
    for ranked_list in lists:
        if ranked_list.weight <= 0:
            continue
        for rank, (record, score) in enumerate(ranked_list.hits, start=1):
            current = fused.get(record.chunk_id)
            if current is None:
                current = RankedChunk(record=record)
                fused[record.chunk_id] = current
            current.fused_score += ranked_list.weight / (k + rank)
            if ranked_list.source.startswith("dense"):
                current.dense_score = (
                    score if current.dense_score is None else max(current.dense_score, score)
                )
                current.dense_rank = (
                    rank if current.dense_rank is None else min(current.dense_rank, rank)
                )
            elif ranked_list.source.startswith("sparse"):
                current.sparse_score = (
                    score if current.sparse_score is None else max(current.sparse_score, score)
                )
                current.sparse_rank = (
                    rank if current.sparse_rank is None else min(current.sparse_rank, rank)
                )

    results = sorted(fused.values(), key=lambda chunk: (-chunk.fused_score, chunk.record.chunk_id))
    return results[:limit] if limit is not None else results
