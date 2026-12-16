"""Hand-calculated tests for retrieval and answer metrics."""

from __future__ import annotations

import math

import pytest

from searchme_kb.evaluation.metrics import (
    answer_relevance,
    citation_correctness,
    citation_coverage,
    claim_support_scores,
    faithfulness,
    has_abstention_language,
    hit_rate_at_k,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
    retrieval_metrics,
    unique_doc_ids,
    unsupported_claim_rate,
)


def test_unique_doc_ids_keeps_first_rank() -> None:
    assert unique_doc_ids(["a", "a", "b", "a", "c"]) == ["a", "b", "c"]


def test_recall_precision_and_hit_use_unique_documents() -> None:
    ranked = ["a", "a", "b", "c"]
    relevance = {"a": 2, "b": 1, "d": 1}

    assert recall_at_k(ranked, relevance, 3) == pytest.approx(2 / 3)
    assert precision_at_k(ranked, relevance, 3) == pytest.approx(2 / 3)
    assert precision_at_k(ranked, relevance, 5) == pytest.approx(2 / 5)
    assert hit_rate_at_k(ranked, relevance, 1) == 1.0
    assert hit_rate_at_k(["x"], relevance, 1) == 0.0


def test_precision_can_drop_when_fewer_than_k_documents_returned() -> None:
    assert precision_at_k(["a"], {"a": 1, "b": 1}, 5) == pytest.approx(1 / 5)


def test_reciprocal_rank_uses_first_relevant_document() -> None:
    assert reciprocal_rank(["x", "b", "a"], {"a": 1, "b": 2}) == pytest.approx(0.5)
    assert reciprocal_rank(["x", "y"], {"a": 1}) == 0.0


def test_ndcg_uses_graded_relevance_and_ideal_order() -> None:
    ranked = ["c", "a", "b"]
    relevance = {"a": 2, "c": 1}
    expected = (1 + 3 / math.log2(3)) / (3 + 1 / math.log2(3))

    assert ndcg_at_k(ranked, relevance, 3) == pytest.approx(expected)
    assert ndcg_at_k(ranked, relevance, 1) == pytest.approx(1 / 3)


def test_retrieval_metrics_emit_every_metric_for_each_k() -> None:
    metrics = retrieval_metrics(["a", "b"], {"a": 1}, [1, 5])
    assert set(metrics) == {
        "mrr",
        "recall@1",
        "precision@1",
        "ndcg@1",
        "hit_rate@1",
        "recall@5",
        "precision@5",
        "ndcg@5",
        "hit_rate@5",
    }
    assert metrics["mrr"] == 1.0


def test_answer_relevance_is_token_f1_and_ignores_citations_and_note() -> None:
    answer = "alpha beta [chunk:c1]\n\nEvidence note: gamma is not verified."
    assert answer_relevance(answer, "alpha beta gamma") == pytest.approx(0.8)
    assert answer_relevance("alpha", "beta") == 0.0


def test_citation_metrics_are_inspectable_counts() -> None:
    citations = [
        {"doc_id": "a", "chunk_id": "c1", "passage": "alpha"},
        {"doc_id": "b", "chunk_id": "c2", "passage": "beta"},
    ]
    assert citation_correctness(citations, {"a": 2}) == pytest.approx(0.5)
    assert citation_correctness([], {"a": 2}) == 0.0
    assert citation_coverage(2, 3) == pytest.approx(2 / 3)
    assert citation_coverage(0, 0) == 0.0


def test_claim_support_strips_markers_and_uses_cited_passages() -> None:
    checks = [
        {"sentence": "alpha beta [chunk:c1]", "chunk_ids": ["c1"]},
        {"sentence": "alpha beta [chunk:c2]", "chunk_ids": ["c2"]},
    ]
    citations = [
        {"chunk_id": "c1", "passage": "alpha beta"},
        {"chunk_id": "c2", "passage": "gamma delta"},
    ]

    assert claim_support_scores(checks, citations) == [1.0, 0.0]
    assert faithfulness([1.0, 0.0]) == pytest.approx(0.5)
    assert unsupported_claim_rate([1.0, 0.0, 0.6], threshold=0.5) == pytest.approx(1 / 3)
    assert faithfulness([]) == 0.0


def test_abstention_language_is_cue_based() -> None:
    assert has_abstention_language("Team size is not stated in the supplied documents.")
    assert has_abstention_language("There is insufficient evidence for that claim.")
    assert not has_abstention_language("The project used reciprocal rank fusion.")
