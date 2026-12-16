from __future__ import annotations

from searchme_kb.rag.bm25 import BM25Index
from searchme_kb.rag.text import (
    content_tokens,
    estimate_tokens,
    normalize_query,
    split_sentences,
    term_coverage,
)
from searchme_kb.rag.types import ChunkRecord


def record(chunk_id: str, text: str, **kwargs) -> ChunkRecord:
    return ChunkRecord(
        chunk_id=chunk_id,
        doc_id=kwargs.get("doc_id", "doc.a"),
        text=text,
        title=kwargs.get("title", "Title"),
        section_path=kwargs.get("section_path", "Section"),
        locator=kwargs.get("locator", "body"),
        source_path=kwargs.get("source_path", "a.md"),
        doc_type=kwargs.get("doc_type", "project"),
        evidence_grade=kwargs.get("evidence_grade", "prototype"),
        claim_status=kwargs.get("claim_status", "user_provided"),
        visibility=kwargs.get("visibility", "public"),
        version="1.0.0",
        updated_at="2026-01-02",
    )


def test_normalize_query_folds_unicode_and_whitespace():
    assert normalize_query("  What\u00a0did\u2019s  Rusty\tdo?  ") == "What did's Rusty do?"
    assert normalize_query("line\x00one") == "lineone"


def test_content_tokens_drop_stopwords_and_split_identifiers():
    assert content_tokens("What is sys_view_count for q2q?") == ["sys", "view", "count", "q2q"]
    assert content_tokens("the and of") == []


def test_term_coverage_reports_missing_terms():
    coverage, matched, missing = term_coverage(["alpha", "beta", "gamma"], ["alpha beta text"])
    assert coverage == 2 / 3
    assert matched == ["alpha", "beta"]
    assert missing == ["gamma"]


def test_estimate_tokens_and_sentence_split():
    assert estimate_tokens("abcd", 4) == 1
    assert estimate_tokens("a" * 9, 4) == 3
    assert split_sentences("One. Two [chunk:a].\n- Three [chunk:b].") == [
        "One.",
        "Two [chunk:a].",
        "- Three [chunk:b].",
    ]


def test_bm25_prefers_rare_exact_terms_and_keeps_field_names():
    index = BM25Index.build(
        [
            record("a", "Dense vectors and hybrid retrieval."),
            record("b", "The sys_view_count field is a popularity signal."),
            record("c", "Dense vectors for another document."),
        ]
    )
    hits = index.search("sys_view_count", limit=3)
    assert hits[0][0].chunk_id == "b"
    assert hits[0][1] > 0
    assert index.stats()["documents"] == 3


def test_bm25_applies_metadata_predicate_and_handles_no_terms():
    records = [
        record("a", "alpha public", visibility="public"),
        record("b", "alpha private", visibility="private"),
    ]
    index = BM25Index.build(records)
    hits = index.search("alpha", limit=10, predicate=lambda item: item.visibility == "public")
    assert [item[0].chunk_id for item in hits] == ["a"]
    assert index.search("the and of", limit=10) == []
