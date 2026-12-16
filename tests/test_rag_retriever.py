from __future__ import annotations

from dataclasses import replace

from searchme_kb.config import Settings
from searchme_kb.rag.bm25 import BM25Index
from searchme_kb.rag.rerank import NoopReranker
from searchme_kb.rag.service import HybridRetriever
from searchme_kb.rag.types import ChunkRecord, RetrievalFilters


def record(chunk_id: str, text: str, *, doc_id: str = "doc.a", visibility: str = "public") -> ChunkRecord:
    return ChunkRecord(
        chunk_id=chunk_id,
        doc_id=doc_id,
        text=text,
        title="Title",
        section_path="Section",
        locator="body",
        source_path="a.md",
        doc_type="project",
        evidence_grade="prototype",
        claim_status="user_provided",
        visibility=visibility,
        version="1.0.0",
        updated_at="2026-01-02",
    )


class FakeEmbedder:
    model = "fake-embed"
    dim = 2

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]


class FakeRepository:
    def __init__(self, records: list[ChunkRecord], dense_order: list[str] | None = None):
        self.records = records
        self.dense_order = dense_order or [record.chunk_id for record in records]
        self.seen_filters: list[RetrievalFilters] = []

    def dense_search(self, vector, *, limit, filters):
        self.seen_filters.append(filters)
        by_id = {record.chunk_id: record for record in self.records}
        items = [
            (by_id[chunk_id], 1.0 - position / 100)
            for position, chunk_id in enumerate(self.dense_order)
            if chunk_id in by_id and filters.matches(by_id[chunk_id])
        ]
        return items[:limit]

    def all_chunks(self, filters=None):
        return list(self.records)


class FakeRewriter:
    model = "fake-rewriter"

    def __init__(self, queries=None, error: Exception | None = None):
        self.queries = queries or []
        self.error = error

    def rewrite(self, query: str) -> list[str]:
        if self.error:
            raise self.error
        return self.queries


class ReverseReranker:
    model = "fake-reranker"

    def rerank(self, query, chunks):
        for position, chunk in enumerate(chunks):
            chunk.rerank_score = float(position)
        return list(reversed(chunks))


def build(settings=None, *, records=None, rewriter=None, reranker=None):
    settings = settings or Settings(top_k=5, dense_limit=10, sparse_limit=10)
    records = records or [
        record("a", "Alpha hybrid retrieval with dense vectors"),
        record("b", "Beta sparse keyword BM25 retrieval"),
        record("c", "Gamma unrelated evaluation notes"),
    ]
    repository = FakeRepository(records, dense_order=["c", "b", "a"])
    retriever = HybridRetriever(
        settings,
        repository,
        FakeEmbedder(),
        reranker or NoopReranker(),
        lambda: BM25Index.build(records),
        rewriter or FakeRewriter(),
    )
    return retriever, repository


def test_hybrid_retrieval_combines_dense_and_sparse_signals():
    retriever, _ = build()
    outcome = retriever.search("alpha BM25 retrieval")
    by_id = {chunk.record.chunk_id: chunk for chunk in outcome.chunks}
    assert "a" in by_id and "b" in by_id
    assert by_id["a"].dense_score is not None and by_id["a"].sparse_score is not None
    assert outcome.metadata["fusion"] == "weighted_reciprocal_rank_fusion"
    assert outcome.metadata["stage_counts"]["returned"] == len(outcome.chunks)
    assert outcome.metadata["params"]["top_k"] == 5


def test_private_filters_are_forced_to_public_unless_configured():
    retriever, repository = build()
    outcome = retriever.search(
        "alpha", filters=RetrievalFilters(visibilities=("private",)), top_k=5
    )
    assert repository.seen_filters[0].visibilities == ("public",)
    assert outcome.metadata["filters"]["visibilities"] == ["public"]


def test_query_rewrite_is_optional_and_failure_is_non_fatal():
    retriever, _ = build(
        replace(Settings(), query_rewrite_enabled=True),
        rewriter=FakeRewriter(["alpha expanded"]),
    )
    outcome = retriever.search("alpha", rewrite=True)
    assert outcome.metadata["rewritten_queries"] == ["alpha expanded"]

    retriever, _ = build(
        replace(Settings(), query_rewrite_enabled=True),
        rewriter=FakeRewriter(error=RuntimeError("rewriter down")),
    )
    outcome = retriever.search("alpha", rewrite=True)
    assert outcome.metadata["rewritten_queries"] == []
    assert outcome.metadata["errors"][0]["stage"] == "rewrite"
    assert outcome.chunks


def test_rerank_stage_reorders_candidates_and_records_model():
    settings = replace(Settings(), rerank_enabled=True, top_k=3)
    retriever, _ = build(settings, reranker=ReverseReranker())
    outcome = retriever.search("alpha", rerank=True)
    assert outcome.chunks[0].score_type == "rerank"
    assert outcome.chunks[0].rerank_score is not None
    assert outcome.metadata["reranker_model"] == settings.rerank_model
    assert outcome.metadata["stage_counts"]["reranked"] > 0


def test_metadata_filter_limits_sparse_and_dense_results():
    records = [
        record("a", "alpha project", doc_id="doc.a"),
        record("b", "alpha experience", doc_id="doc.b"),
    ]
    retriever, _ = build(records=records)
    outcome = retriever.search("alpha", filters=RetrievalFilters(doc_ids=("doc.b",)))
    assert [chunk.record.doc_id for chunk in outcome.chunks] == ["doc.b"]
