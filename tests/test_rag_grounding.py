from __future__ import annotations

from searchme_kb.rag.grounding import (
    INSUFFICIENT_ANSWER,
    UNVERIFIED_ANSWER,
    assess_evidence,
    ground_answer,
    is_insufficient_response,
)
from searchme_kb.rag.types import ChunkRecord, ContextChunk, RankedChunk


def context(chunk_id: str, text: str, *, claim_status: str = "user_provided") -> ContextChunk:
    record = ChunkRecord(
        chunk_id=chunk_id,
        doc_id=f"doc.{chunk_id}",
        text=text,
        title="Title",
        section_path="Section",
        locator="body",
        source_path="a.md",
        doc_type="project",
        evidence_grade="prototype",
        claim_status=claim_status,
        visibility="public",
        version="1.0.0",
        updated_at="2026-01-02",
    )
    return ContextChunk(ranked=RankedChunk(record=record), text=text, estimated_tokens=1)


def test_grounding_keeps_only_cited_and_maps_citations():
    allowed = {
        "a": context("a", "Alpha hybrid retrieval combines dense and sparse scoring."),
        "b": context("b", "Beta evaluation uses relevance labels.", claim_status="verified"),
    }
    raw = (
        "Alpha retrieval combines dense and sparse scoring [chunk:a]. "
        "This sentence has no citation. "
        "This one cites nothing real [chunk:zzz]. "
        "Evaluation uses relevance labels [chunk:b]."
    )
    grounded = ground_answer(raw, allowed)
    assert grounded.status == "answered"
    assert "no citation" not in grounded.answer
    assert "nothing real" not in grounded.answer
    assert {citation["chunk_id"] for citation in grounded.citations} == {"a", "b"}
    assert grounded.citations[0]["passage"].startswith("Alpha")
    assert grounded.citations[0]["source_url"] is None
    assert grounded.grounding["dropped_reasons"] == {"missing_citation": 1, "invalid_citation": 1}
    assert "Evidence note" in grounded.answer
    assert grounded.grounding["evidence_note"]


def test_grounding_withholds_when_nothing_is_cited():
    grounded = ground_answer("A confident unsupported claim.", {"a": context("a", "text")})
    assert grounded.status == "withheld_unverified"
    assert grounded.answer == UNVERIFIED_ANSWER
    assert grounded.citations == []


def test_grounding_can_reject_weak_lexical_overlap():
    allowed = {"a": context("a", "Completely unrelated material about gardening.")}
    grounded = ground_answer(
        "ServiceNow search ranking improved [chunk:a]", allowed, min_citation_overlap=0.9
    )
    assert grounded.status == "withheld_unverified"
    assert grounded.grounding["dropped_reasons"] == {"weak_citation_support": 1}


def test_grounding_removes_invalid_marker_but_keeps_valid_one():
    allowed = {"a": context("a", "Alpha retrieval uses BM25.")}
    grounded = ground_answer("Alpha retrieval uses BM25 [chunk:a] [chunk:fake].", allowed)
    assert grounded.status == "answered"
    assert "[chunk:fake]" not in grounded.answer
    assert "[chunk:a]" in grounded.answer
    assert grounded.grounding["invalid_citation_markers"] == 1


def test_evidence_sufficiency_thresholds():
    sufficient = assess_evidence(
        "alpha beta", ["alpha beta text"], query_terms=["alpha", "beta"], partial_term_coverage=0.6
    )
    partial = assess_evidence(
        "alpha beta", ["alpha only"], query_terms=["alpha", "beta"], partial_term_coverage=0.6
    )
    missing = assess_evidence("alpha beta", [], query_terms=["alpha", "beta"])
    unrelated = assess_evidence("alpha beta", ["gamma"], query_terms=["alpha", "beta"])
    assert sufficient.level == "sufficient" and sufficient.sufficient
    assert partial.level == "partial" and partial.sufficient
    assert missing.level == "insufficient" and "no_retrieved_context" in missing.reasons
    assert unrelated.level == "insufficient"
    assert unrelated.score == 0.0


def test_insufficient_marker_detection_and_answer_constant():
    assert is_insufficient_response("INSUFFICIENT_EVIDENCE")
    assert not is_insufficient_response("An answer")
    assert "does not contain enough information" in INSUFFICIENT_ANSWER
