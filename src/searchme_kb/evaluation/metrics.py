"""Deterministic retrieval and generation metrics.

Retrieval metrics operate on unique document IDs in rank order, not raw chunks. A document
appears at the rank of its first retrieved chunk. This avoids rewarding a retriever for
returning many chunks from the same relevant document and makes the labels reviewable at
the same granularity as the knowledge corpus.

Generation metrics are deliberately inspectable lexical checks. They do not claim to be
entailment or human judgment; the report records that limitation.
"""

from __future__ import annotations

import math
import re
from typing import Any, Iterable

from ..rag.text import content_tokens, lexical_overlap

_CITATION = re.compile(r"\[chunk:[A-Za-z0-9_.:-]+\]")
_EVIDENCE_NOTE = re.compile(r"evidence note:.*$", re.IGNORECASE | re.DOTALL)
_ABSTENTION_CUES = (
    "insufficient",
    "not supplied",
    "not stated",
    "not documented",
    "not claimed",
    "not establish",
    "does not establish",
    "unknown",
    "no qps",
    "no evidence",
    "not enough information",
    "not contain enough information",
)


def unique_doc_ids(ranked_doc_ids: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(ranked_doc_ids))


def recall_at_k(ranked_doc_ids: list[str], relevance: dict[str, int], k: int) -> float:
    relevant = {doc_id for doc_id, grade in relevance.items() if grade > 0}
    if not relevant:
        return 0.0
    found = set(unique_doc_ids(ranked_doc_ids)[:k]) & relevant
    return len(found) / len(relevant)


def precision_at_k(ranked_doc_ids: list[str], relevance: dict[str, int], k: int) -> float:
    if k <= 0:
        return 0.0
    found = set(unique_doc_ids(ranked_doc_ids)[:k]) & {
        doc_id for doc_id, grade in relevance.items() if grade > 0
    }
    return len(found) / k


def hit_rate_at_k(ranked_doc_ids: list[str], relevance: dict[str, int], k: int) -> float:
    relevant = {doc_id for doc_id, grade in relevance.items() if grade > 0}
    return 1.0 if set(unique_doc_ids(ranked_doc_ids)[:k]) & relevant else 0.0


def reciprocal_rank(ranked_doc_ids: list[str], relevance: dict[str, int]) -> float:
    relevant = {doc_id for doc_id, grade in relevance.items() if grade > 0}
    for rank, doc_id in enumerate(unique_doc_ids(ranked_doc_ids), start=1):
        if doc_id in relevant:
            return 1.0 / rank
    return 0.0


def _dcg(grades: list[int]) -> float:
    return sum(
        (2**grade - 1) / math.log2(rank + 1)
        for rank, grade in enumerate(grades, start=1)
        if grade > 0
    )


def ndcg_at_k(ranked_doc_ids: list[str], relevance: dict[str, int], k: int) -> float:
    ranked = unique_doc_ids(ranked_doc_ids)[:k]
    actual = _dcg([relevance.get(doc_id, 0) for doc_id in ranked])
    ideal_grades = sorted((grade for grade in relevance.values() if grade > 0), reverse=True)[:k]
    ideal = _dcg(ideal_grades)
    return actual / ideal if ideal else 0.0


def retrieval_metrics(
    ranked_doc_ids: list[str], relevance: dict[str, int], k_values: Iterable[int]
) -> dict[str, float]:
    metrics: dict[str, float] = {"mrr": reciprocal_rank(ranked_doc_ids, relevance)}
    for k in k_values:
        metrics[f"recall@{k}"] = recall_at_k(ranked_doc_ids, relevance, k)
        metrics[f"precision@{k}"] = precision_at_k(ranked_doc_ids, relevance, k)
        metrics[f"ndcg@{k}"] = ndcg_at_k(ranked_doc_ids, relevance, k)
        metrics[f"hit_rate@{k}"] = hit_rate_at_k(ranked_doc_ids, relevance, k)
    return metrics


def _answer_tokens(text: str) -> list[str]:
    without_note = _EVIDENCE_NOTE.sub(" ", text)
    return content_tokens(_CITATION.sub(" ", without_note))


def answer_relevance(answer: str, reference_answer: str) -> float:
    """Token F1 between the final answer and the labeled reference answer.

    This measures lexical agreement with a reference answer, not semantic entailment. It
    penalizes both omissions and extra unrelated text, which is useful for a repeatable
    baseline but can under-credit valid paraphrases.
    """
    actual = _answer_tokens(answer)
    reference = _answer_tokens(reference_answer)
    if not actual or not reference:
        return 0.0
    actual_counts: dict[str, int] = {}
    reference_counts: dict[str, int] = {}
    for token in actual:
        actual_counts[token] = actual_counts.get(token, 0) + 1
    for token in reference:
        reference_counts[token] = reference_counts.get(token, 0) + 1
    overlap = sum(
        min(count, reference_counts.get(token, 0)) for token, count in actual_counts.items()
    )
    if overlap == 0:
        return 0.0
    precision = overlap / len(actual)
    recall = overlap / len(reference)
    return 2 * precision * recall / (precision + recall)


def citation_correctness(citations: list[dict[str, Any]], relevance: dict[str, int]) -> float:
    """Share of returned citations whose document is labeled relevant."""
    if not citations:
        return 0.0
    correct = sum(
        1
        for citation in citations
        if relevance.get(str(citation.get("doc_id") or ""), 0) > 0
    )
    return correct / len(citations)


def citation_coverage(cited_sentences: int, generated_sentences: int) -> float:
    if generated_sentences <= 0:
        return 0.0
    return min(1.0, cited_sentences / generated_sentences)


def claim_support_scores(
    claim_checks: list[dict[str, Any]], citations: list[dict[str, Any]]
) -> list[float]:
    """Lexical support per claim, recomputed without citation markers.

    The grounding layer's stored support includes citation markers in its sentence text.
    Those markers are not claims, so the evaluation recomputes overlap against the cited
    passages after removing them.
    """
    passages = {
        str(citation.get("chunk_id") or ""): str(citation.get("passage") or "")
        for citation in citations
    }
    scores: list[float] = []
    for check in claim_checks:
        chunk_ids = [str(item) for item in check.get("chunk_ids") or []]
        cited = [passages[chunk_id] for chunk_id in chunk_ids if passages.get(chunk_id)]
        sentence = _CITATION.sub(" ", str(check.get("sentence") or ""))
        scores.append(lexical_overlap(sentence, cited))
    return scores


def faithfulness(support_scores: list[float]) -> float:
    """Mean lexical support of kept answer sentences against their cited passages."""
    if not support_scores:
        return 0.0
    return sum(support_scores) / len(support_scores)


def unsupported_claim_rate(support_scores: list[float], *, threshold: float) -> float:
    """Share of kept claims whose lexical support falls below the threshold."""
    if not support_scores:
        return 0.0
    return sum(1 for score in support_scores if score < threshold) / len(support_scores)


def has_abstention_language(text: str) -> bool:
    """Cue-based check for an explicit statement that evidence is missing.

    This is a companion to an ``insufficient_evidence`` status, not a semantic proof.
    Some questions ask for values whose absence is itself documented; an extractive
    answer can correctly say those values were not supplied while still returning a
    non-empty answer.
    """
    lowered = text.casefold()
    return any(cue in lowered for cue in _ABSTENTION_CUES)
