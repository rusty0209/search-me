from __future__ import annotations

from searchme_kb.rag.context import select_context
from searchme_kb.rag.fusion import RankedList, reciprocal_rank_fusion
from searchme_kb.rag.types import ChunkRecord, RankedChunk


def record(chunk_id: str, text: str = "text", doc_id: str = "doc.a") -> ChunkRecord:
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
        visibility="public",
        version="1.0.0",
        updated_at="2026-01-02",
    )


def test_rrf_combines_lists_and_preserves_signal_scores():
    a, b = record("a"), record("b")
    fused = reciprocal_rank_fusion(
        [
            RankedList("dense:q0", [(a, 0.9), (b, 0.5)], weight=1.0),
            RankedList("sparse:q0", [(b, 7.0), (a, 3.0)], weight=1.0),
        ],
        k=60,
    )
    by_id = {chunk.record.chunk_id: chunk for chunk in fused}
    assert set(by_id) == {"a", "b"}
    assert by_id["a"].dense_score == 0.9
    assert by_id["a"].sparse_score == 3.0
    assert by_id["a"].dense_rank == 1
    assert by_id["a"].sparse_rank == 2
    assert by_id["a"].fused_score > 0


def test_rrf_weights_and_limit_change_order():
    a, b = record("a"), record("b")
    dense = RankedList("dense:q0", [(a, 1.0)], weight=3.0)
    sparse = RankedList("sparse:q0", [(b, 1.0)], weight=1.0)
    assert [chunk.record.chunk_id for chunk in reciprocal_rank_fusion([dense, sparse])] == ["a", "b"]
    assert [
        chunk.record.chunk_id
        for chunk in reciprocal_rank_fusion([dense, sparse], limit=1)
    ] == ["a"]


def test_context_respects_budget_and_per_document_limit():
    chunks = [
        RankedChunk(record("a1", "one " * 10, "doc.a")),
        RankedChunk(record("a2", "two " * 10, "doc.a")),
        RankedChunk(record("b1", "three " * 10, "doc.b")),
    ]
    selection = select_context(chunks, max_chunks=3, max_tokens=30, per_doc_limit=1, chars_per_token=4)
    assert [entry.record.chunk_id for entry in selection.chunks] == ["a1", "b1"]
    assert any(item["reason"] == "per_document_limit" for item in selection.dropped_chunks)
    assert selection.total_tokens <= 30


def test_context_truncates_a_single_oversized_chunk():
    chunks = [RankedChunk(record("a", "word " * 200))]
    selection = select_context(chunks, max_chunks=1, max_tokens=10, per_doc_limit=3, chars_per_token=4)
    assert len(selection.chunks) == 1
    assert selection.chunks[0].truncated is True
    assert len(selection.chunks[0].text) <= 40
    assert selection.chunks[0].record.text == "word " * 200
