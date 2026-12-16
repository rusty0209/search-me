"""Chunk repository over a vector store.

Dense retrieval and payload scans go through one adapter so the API and tests do not
depend on Qdrant types. Metadata filters are pushed into the store (server-side for
Qdrant) and re-applied here as a defence against adapter drift.
"""

from __future__ import annotations

from typing import Protocol

from ..store import VectorStore
from .types import ChunkRecord, RetrievalFilters


class ChunkRepository(Protocol):
    def dense_search(
        self, vector: list[float], *, limit: int, filters: RetrievalFilters
    ) -> list[tuple[ChunkRecord, float]]: ...

    def all_chunks(self, filters: RetrievalFilters | None = None) -> list[ChunkRecord]: ...


class StoreChunkRepository:
    def __init__(self, store: VectorStore) -> None:
        self.store = store

    def dense_search(
        self, vector: list[float], *, limit: int, filters: RetrievalFilters
    ) -> list[tuple[ChunkRecord, float]]:
        hits = self.store.search(vector, limit, filters.to_store_filter())
        results: list[tuple[ChunkRecord, float]] = []
        for hit in hits:
            try:
                record = ChunkRecord.from_payload(hit.payload)
            except ValueError:
                continue
            if filters.matches(record):
                results.append((record, float(hit.score)))
        results.sort(key=lambda item: (-item[1], item[0].chunk_id))
        return results

    def all_chunks(self, filters: RetrievalFilters | None = None) -> list[ChunkRecord]:
        records: dict[str, ChunkRecord] = {}
        for payload in self.store.payloads():
            try:
                record = ChunkRecord.from_payload(payload)
            except ValueError:
                continue
            if filters is not None and not filters.matches(record):
                continue
            records[record.chunk_id] = record
        return sorted(records.values(), key=lambda record: (record.doc_id, record.ordinal, record.chunk_id))
