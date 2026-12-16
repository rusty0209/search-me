"""In-process BM25 index over chunk payloads.

Why BM25 exists next to dense vectors: embeddings smooth over identifiers, field
names and rare exact terms (``sys_view_count``, ``q2q``). BM25 scores exact term
occurrence with length normalization and inverse document frequency, so rare literal
terms stay retrievable even when their embedding neighbours are noisy.

The index is built from chunk payloads, not from a separate store. That keeps the
knowledge base single-sourced, at the cost of rebuilding the index per process (or
after ingestion). For a personal corpus that is cheap; large deployments should move
sparse scoring into the search engine.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Callable

from .text import content_tokens
from .types import ChunkRecord

Predicate = Callable[[ChunkRecord], bool]


@dataclass
class BM25Index:
    records: list[ChunkRecord]
    k1: float = 1.5
    b: float = 0.75
    _postings: dict[str, list[tuple[int, int]]] = field(default_factory=dict, repr=False)
    _lengths: list[int] = field(default_factory=list, repr=False)
    _avg_length: float = 0.0
    _doc_freq: dict[str, int] = field(default_factory=dict, repr=False)

    @classmethod
    def build(
        cls, records: list[ChunkRecord], *, k1: float = 1.5, b: float = 0.75
    ) -> "BM25Index":
        index = cls(records=list(records), k1=k1, b=b)
        postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        doc_freq: dict[str, int] = defaultdict(int)
        lengths: list[int] = []
        for position, record in enumerate(index.records):
            tokens = content_tokens(record.text)
            lengths.append(len(tokens))
            counts = Counter(tokens)
            for token, frequency in counts.items():
                postings[token].append((position, frequency))
                doc_freq[token] += 1
        index._postings = dict(postings)
        index._doc_freq = dict(doc_freq)
        index._lengths = lengths
        index._avg_length = sum(lengths) / len(lengths) if lengths else 0.0
        return index

    @property
    def document_count(self) -> int:
        return len(self.records)

    @property
    def term_count(self) -> int:
        return len(self._postings)

    def stats(self) -> dict[str, float | int]:
        return {
            "documents": self.document_count,
            "terms": self.term_count,
            "average_document_terms": round(self._avg_length, 2),
        }

    def search(
        self,
        query: str,
        *,
        limit: int = 30,
        predicate: Predicate | None = None,
    ) -> list[tuple[ChunkRecord, float]]:
        """Rank chunks for a query, optionally restricted by a metadata predicate."""
        if limit <= 0:
            return []
        terms = list(dict.fromkeys(content_tokens(query)))
        if not terms or not self.records or self._avg_length == 0:
            return []

        scores: dict[int, float] = defaultdict(float)
        total = len(self.records)
        for term in terms:
            postings = self._postings.get(term)
            if not postings:
                continue
            df = self._doc_freq.get(term, 0)
            idf = math.log(1.0 + (total - df + 0.5) / (df + 0.5))
            for position, frequency in postings:
                length = self._lengths[position]
                denominator = frequency + self.k1 * (
                    1.0 - self.b + self.b * (length / self._avg_length)
                )
                scores[position] += idf * (frequency * (self.k1 + 1.0)) / denominator

        ranked: list[tuple[ChunkRecord, float]] = []
        for position, score in scores.items():
            record = self.records[position]
            if predicate is not None and not predicate(record):
                continue
            ranked.append((record, score))
        ranked.sort(key=lambda item: (-item[1], item[0].chunk_id))
        return ranked[:limit]
