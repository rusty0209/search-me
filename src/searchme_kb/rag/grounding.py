"""Evidence sufficiency and answer grounding.

Two separate guarantees:

* sufficiency decides whether the retrieved context is worth answering from at all;
* grounding enforces that every sentence shown as an answer cites a retrieved chunk.

Grounding is a withholding policy, not entailment verification. It removes uncited and
invalidly cited sentences, and can optionally reject sentences whose lexical overlap
with the cited passage is below ``MIN_CITATION_OVERLAP``. That catches dangling or
fabricated citations but cannot prove a passage entails a claim.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .text import lexical_overlap, term_coverage
from .types import ContextChunk

INSUFFICIENT_ANSWER = "The knowledge base does not contain enough information to answer this question."
UNVERIFIED_ANSWER = (
    "The generated answer could not be verified against the retrieved sources, so it was withheld."
)
EVIDENCE_NOTE = (
    "Evidence note: one or more cited knowledge documents are marked user-provided or "
    "needing evidence, so those statements are not independently verified."
)
INSUFFICIENT_MARKER = "INSUFFICIENT_EVIDENCE"

CITATION = re.compile(r"\[chunk:([A-Za-z0-9_.:-]+)\]")


@dataclass
class EvidenceAssessment:
    level: str
    score: float
    reasons: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)

    @property
    def sufficient(self) -> bool:
        return self.level != "insufficient"

    def as_dict(self) -> dict[str, Any]:
        return {
            "level": self.level,
            "sufficient": self.sufficient,
            "score": round(self.score, 4),
            "reasons": list(self.reasons),
            "metrics": dict(self.metrics),
        }


def assess_evidence(
    query: str,
    texts: list[str],
    *,
    query_terms: list[str],
    min_term_coverage: float = 0.2,
    partial_term_coverage: float = 0.6,
) -> EvidenceAssessment:
    """Conservative lexical sufficiency signal.

    This is intentionally simple and inspectable. It can under-answer paraphrases that
    share no terms with the corpus, which is safer than presenting unsupported text.
    """
    coverage, matched, missing = term_coverage(query_terms, texts)
    metrics = {
        "query_terms": query_terms,
        "matched_terms": matched,
        "missing_terms": missing,
        "term_coverage": round(coverage, 4),
        "chunks": len(texts),
        "thresholds": {
            "min_term_coverage": min_term_coverage,
            "partial_term_coverage": partial_term_coverage,
        },
    }
    if not texts:
        return EvidenceAssessment(
            level="insufficient", score=0.0, reasons=["no_retrieved_context"], metrics=metrics
        )
    if not query_terms or coverage < min_term_coverage:
        return EvidenceAssessment(
            level="insufficient",
            score=coverage,
            reasons=["term_coverage_below_minimum"],
            metrics=metrics,
        )
    if coverage < partial_term_coverage:
        return EvidenceAssessment(
            level="partial",
            score=coverage,
            reasons=["term_coverage_below_partial_threshold"],
            metrics=metrics,
        )
    return EvidenceAssessment(level="sufficient", score=coverage, reasons=[], metrics=metrics)


def is_insufficient_response(text: str) -> bool:
    return INSUFFICIENT_MARKER.lower() in text.strip().lower()


@dataclass
class GroundedAnswer:
    answer: str
    citations: list[dict[str, Any]]
    grounding: dict[str, Any]
    status: str

    @property
    def withheld(self) -> bool:
        return self.status != "answered"


def _citation(entry: ContextChunk) -> dict[str, Any]:
    record = entry.record
    return {
        "marker": f"[chunk:{record.chunk_id}]",
        "chunk_id": record.chunk_id,
        "doc_id": record.doc_id,
        "title": record.title,
        "section_path": record.section_path,
        "section_heading": record.section_heading,
        "source_path": record.source_path,
        "source_url": record.source_url,
        "urls": list(record.urls),
        "locator": record.locator,
        "char_start": record.char_start,
        "char_end": record.char_end,
        "passage": entry.text,
        "truncated": entry.truncated,
        "version": record.version,
        "evidence_grade": record.evidence_grade,
        "claim_status": record.claim_status,
    }


def ground_answer(
    raw_answer: str,
    allowed: dict[str, ContextChunk],
    *,
    min_citation_overlap: float = 0.0,
) -> GroundedAnswer:
    from .text import split_sentences

    kept: list[str] = []
    citations: dict[str, dict[str, Any]] = {}
    claim_checks: list[dict[str, Any]] = []
    dropped: dict[str, int] = {}
    invalid_markers = 0
    weak_support = 0

    def drop(reason: str) -> None:
        dropped[reason] = dropped.get(reason, 0) + 1

    for sentence in split_sentences(raw_answer):
        markers = CITATION.findall(sentence)
        if not markers:
            drop("missing_citation")
            continue
        valid_ids = [marker for marker in markers if marker in allowed]
        invalid_markers += len(markers) - len(valid_ids)
        if not valid_ids:
            drop("invalid_citation")
            continue

        cleaned = sentence
        for marker in markers:
            if marker not in allowed:
                cleaned = cleaned.replace(f"[chunk:{marker}]", "")
        cleaned = cleaned.strip()

        passages = [allowed[chunk_id].text for chunk_id in dict.fromkeys(valid_ids)]
        support = lexical_overlap(cleaned, passages)
        if min_citation_overlap > 0 and support < min_citation_overlap:
            weak_support += 1
            drop("weak_citation_support")
            continue

        kept.append(cleaned)
        for chunk_id in dict.fromkeys(valid_ids):
            if chunk_id not in citations:
                citations[chunk_id] = _citation(allowed[chunk_id])
        claim_checks.append(
            {
                "sentence": cleaned,
                "chunk_ids": list(dict.fromkeys(valid_ids)),
                "lexical_support": round(support, 4),
                "claim_statuses": sorted(
                    {allowed[chunk_id].record.claim_status for chunk_id in valid_ids}
                ),
            }
        )

    status = "answered"
    answer = " ".join(kept).strip()
    if not kept:
        status = "withheld_unverified"
        answer = UNVERIFIED_ANSWER

    unverified_statuses = {"user_provided", "needs_evidence"}
    note = ""
    if status == "answered" and any(
        citation["claim_status"] in unverified_statuses for citation in citations.values()
    ):
        note = EVIDENCE_NOTE
        answer = f"{answer}\n\n{note}"

    grounding = {
        "status": status,
        "policy": "cited_sentences_only",
        "cited_sentences": len(kept),
        "dropped_sentences": sum(dropped.values()),
        "dropped_reasons": dropped,
        "invalid_citation_markers": invalid_markers,
        "weak_support_sentences": weak_support,
        "min_citation_overlap": min_citation_overlap,
        "claim_checks": claim_checks,
        "evidence_note": note,
        "limitations": (
            "Citation validation checks that markers reference retrieved passages and "
            "optionally measures lexical overlap. It does not perform entailment "
            "verification, so a cited sentence can still be a misreading of its source."
        ),
    }
    return GroundedAnswer(
        answer=answer,
        citations=list(citations.values()),
        grounding=grounding,
        status=status,
    )
