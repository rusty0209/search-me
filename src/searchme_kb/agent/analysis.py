"""Evidence relevance, scope labels and simple cross-checks.

These checks are deliberately conservative and inspectable. They do not attempt to
perform entailment. They keep the provenance labels attached, reject passages with no
specific query overlap, and flag obvious contradictions for human review.
"""

from __future__ import annotations

import re
from typing import Any

from ..rag.text import content_tokens, split_sentences, term_coverage
from .plan import research_terms
from .types import EvidenceItem, ResearchSubquestion

MIN_EVIDENCE_COVERAGE = 0.2

_NEGATION = re.compile(
    r"\b(not|no|never|without|failed|fail|cannot|can't|didn't|doesn't|isn't|wasn't|weren't)\b",
    re.IGNORECASE,
)

_ACTION = re.compile(
    r"\b(built|build|builds|created|implemented|designed|developed|deployed|shipped|"
    r"improved|reduced|increased|led|owned|launched|migrated|evaluated|rewrote)\b",
    re.IGNORECASE,
)

_GRADE_WARNINGS = {
    "production": "Marked production; personal ownership and role still need verification.",
    "prototype": "Prototype; not a production deployment.",
    "experiment": "Experiment; not a production deployment.",
    "coursework": "Coursework; not professional experience.",
    "personal": "Personal work; not professional experience.",
    "reference": "Reference material; not evidence of Rusty's own work.",
}

_GAP_CUES = frozenset({"gap", "gaps", "missing", "limitation", "limitations", "unsupported", "needs"})

_DOC_TYPE_WARNINGS = {
    "technology": "Technology inventory; a listed tool is not evidence of applied work.",
    "reference": "Reference material; not evidence of Rusty's own work.",
    "source_document": "Source artifact; it does not by itself establish Rusty's role.",
}

_CLAIM_WARNINGS = {
    "verified": "Document-level claim status is verified; inspect the underlying artifact.",
    "user_provided": "User-provided claim; not independently verified in this corpus.",
    "needs_evidence": "The corpus marks this claim as needing evidence.",
}


def support_label(claim_status: str) -> str:
    if claim_status == "verified":
        return "confirmed"
    if claim_status == "user_provided":
        return "reported"
    return "needs_evidence"


def scope_warnings(
    claim_status: str, evidence_grade: str, doc_type: str = ""
) -> list[str]:
    warnings: list[str] = []
    if claim_status in _CLAIM_WARNINGS:
        warnings.append(_CLAIM_WARNINGS[claim_status])
    if evidence_grade in _GRADE_WARNINGS:
        warnings.append(_GRADE_WARNINGS[evidence_grade])
    if doc_type in _DOC_TYPE_WARNINGS:
        warnings.append(_DOC_TYPE_WARNINGS[doc_type])
    return warnings


def evaluate_result(
    result: dict[str, Any],
    subquestion: ResearchSubquestion,
) -> tuple[EvidenceItem, bool, str | None]:
    """Turn a retrieval result into evidence and decide whether it is on-topic."""

    terms = research_terms(subquestion.question, subquestion.retrieval_query)
    text = str(result.get("text") or "")
    coverage, matched, _missing = term_coverage(terms, [text])
    selected = bool(matched) and coverage >= MIN_EVIDENCE_COVERAGE
    reason = None if selected else "low_specific_query_overlap"
    doc_type = str(result.get("doc_type") or "")
    if selected and doc_type in {"technology", "reference"}:
        # A tool inventory can be a useful gap signal, but it is not evidence of
        # applied experience. Only admit it when the subquestion is specifically about
        # gaps and the passage contains an explicit gap cue.
        gap_signal = bool(set(content_tokens(text)) & _GAP_CUES)
        if subquestion.focus != "evidence_gaps" or not gap_signal:
            selected = False
            reason = "technology_or_reference_not_experience_evidence"

    item = EvidenceItem(
        chunk_id=str(result.get("chunk_id") or ""),
        doc_id=str(result.get("doc_id") or ""),
        title=str(result.get("title") or ""),
        section_path=str(result.get("section_path") or ""),
        section_heading=str(result.get("section_heading") or ""),
        locator=str(result.get("locator") or ""),
        source_path=str(result.get("source_path") or ""),
        source_url=result.get("source_url"),
        urls=list(result.get("urls") or []),
        text=text,
        claim_status=str(result.get("claim_status") or ""),
        evidence_grade=str(result.get("evidence_grade") or ""),
        doc_type=doc_type,
        score=float(result.get("score") or 0.0),
        fused_score=(
            float(result["fused_score"]) if result.get("fused_score") is not None else None
        ),
        score_type=str(result.get("score_type") or ""),
        retrieved_by=[subquestion.id],
        matched_terms=matched,
        coverage=coverage,
        support_label=support_label(str(result.get("claim_status") or "")),
        scope_warnings=scope_warnings(
            str(result.get("claim_status") or ""),
            str(result.get("evidence_grade") or ""),
            doc_type,
        ),
    )
    return item, selected, reason


def excerpt(text: str, terms: list[str], *, max_chars: int = 320) -> tuple[str, bool]:
    """Choose an exact source sentence, truncated only when it is too long."""

    sentences = split_sentences(text) or [text.strip()]
    wanted = set(terms)

    def score(sentence: str) -> tuple[int, int]:
        overlap = len(set(content_tokens(sentence)) & wanted)
        return overlap, -len(sentence)

    chosen = max(sentences, key=score).strip()
    if len(chosen) <= max_chars:
        return chosen, False
    window = chosen[:max_chars]
    cut = window.rfind(" ")
    if cut >= max_chars // 2:
        window = window[:cut]
    return window.rstrip(), True


def _negated(sentence: str) -> bool:
    return bool(_NEGATION.search(sentence))


def detect_conflicts(items: list[EvidenceItem], *, max_pairs: int = 8) -> list[dict[str, Any]]:
    """Flag sentence pairs from different documents with opposing negation.

    This is a review signal, not a factual verdict. It only compares sentences with
    substantial lexical overlap, and it never resolves which passage is correct.
    """

    conflicts: list[dict[str, Any]] = []
    for left_index, left in enumerate(items):
        for right in items[left_index + 1 :]:
            if left.doc_id == right.doc_id or left.doc_id == "" or right.doc_id == "":
                continue
            if left.chunk_id == right.chunk_id:
                continue
            for left_sentence in split_sentences(left.text):
                for right_sentence in split_sentences(right.text):
                    left_terms = set(content_tokens(left_sentence))
                    right_terms = set(content_tokens(right_sentence))
                    shared = left_terms & right_terms
                    if len(shared) < 2 or _negated(left_sentence) == _negated(right_sentence):
                        continue
                    # Require an affirmative action in both sentences. This avoids
                    # treating "no production X is claimed" and "X ownership is a gap"
                    # as a contradiction: both describe absence.
                    if not (_ACTION.search(left_sentence) and _ACTION.search(right_sentence)):
                        continue
                    union = left_terms | right_terms
                    jaccard = len(shared) / len(union) if union else 0.0
                    if jaccard < 0.3:
                        continue
                    conflicts.append(
                        {
                            "type": "potential_negation_conflict",
                            "resolution": "unresolved",
                            "review_required": True,
                            "shared_terms": sorted(shared),
                            "left": {
                                "chunk_id": left.chunk_id,
                                "doc_id": left.doc_id,
                                "title": left.title,
                                "sentence": left_sentence,
                                "claim_status": left.claim_status,
                                "evidence_grade": left.evidence_grade,
                            },
                            "right": {
                                "chunk_id": right.chunk_id,
                                "doc_id": right.doc_id,
                                "title": right.title,
                                "sentence": right_sentence,
                                "claim_status": right.claim_status,
                                "evidence_grade": right.evidence_grade,
                            },
                        }
                    )
                    if len(conflicts) >= max_pairs:
                        return conflicts
    return conflicts
