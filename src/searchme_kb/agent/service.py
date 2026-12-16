"""Investigation agent built on top of hybrid retrieval.

The agent is a deterministic workflow rather than an autonomous tool loop:

interpret -> plan -> retrieve -> select/reject -> cross-check -> assess -> report.

That choice keeps every intermediate result observable and makes the no-invention
constraints testable. No generated prose is used for factual statements; facts in the
answer are exact passages selected from retrieved chunks.
"""

from __future__ import annotations

import re
from typing import Any, Protocol

from ..rag.grounding import INSUFFICIENT_ANSWER
from ..rag.types import RetrievalFilters
from .analysis import detect_conflicts, evaluate_result, excerpt
from .plan import interpret_question, plan_subquestions, research_terms
from .types import EvidenceItem, ResearchSubquestion

MAX_TOP_K_PER_QUESTION = 10
MAX_SUBQUESTIONS = 10
MAX_ANSWER_FACTS = 6


class SearchBackend(Protocol):
    def search(
        self,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        top_k: int | None = None,
        rewrite: bool | None = None,
        rerank: bool | None = None,
    ) -> dict[str, Any]: ...


_GRADE_PRIORITY = {
    "production": 0,
    "prototype": 1,
    "personal": 2,
    "experiment": 3,
    "coursework": 4,
    "reference": 5,
}
_LABEL_PRIORITY = {"confirmed": 0, "reported": 1, "needs_evidence": 2}


class InvestigationAgent:
    def __init__(self, backend: SearchBackend, llm: Any | None = None) -> None:
        self.llm = llm
        self.backend = backend

    def investigate(
        self,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        top_k_per_question: int = 4,
        max_subquestions: int = 6,
        synthesize: bool = False,
    ) -> dict[str, Any]:
        result = self._investigate(
            query,
            filters=filters,
            top_k_per_question=top_k_per_question,
            max_subquestions=max_subquestions,
        )
        if synthesize:
            result["model_synthesis"] = self._synthesize(query, result)
            result["model"]["llm_used"] = result["model_synthesis"]["status"] == "ok"
        return result

    def _synthesize(self, query: str, result: dict[str, Any]) -> dict[str, Any]:
        """Optional model-written summary of the already-selected evidence.

        The deterministic investigation is always returned unchanged. This step goes through
        the shared provider abstraction. If the provider is down the result carries an explicit
        error; nothing is fabricated or silently substituted.
        """
        from ..rag.llm import LLMError

        citations = result.get("citations") or []
        if self.llm is None:
            return {"status": "unavailable", "error": "no answer model is configured"}
        if not citations:
            return {"status": "skipped", "error": "no evidence was selected to summarize"}
        passages = "\n\n".join(
            f"[{index}] {c.get('title', '')} ({c.get('locator') or c.get('section_heading') or ''})\n"
            f"{c.get('passage', '')}"
            for index, c in enumerate(citations, start=1)
        )
        system = (
            "You summarize evidence for a recruiter-facing knowledge base. Use only the numbered "
            "passages. Cite every factual sentence with its number in square brackets, such as [1]. "
            "Do not add facts, metrics or responsibilities that the passages do not state. "
            "Keep coursework, prototypes and production work distinct. If the passages do not "
            "answer the question, say so plainly."
        )
        user = f"QUESTION:\n{query}\n\nPASSAGES:\n{passages}\n\nWrite a short, cited summary."
        try:
            response = self.llm.complete(system=system, user=user)
        except LLMError as exc:
            return {"status": "unavailable", "error": str(exc)}

        used = {int(n) for n in re.findall(r"\[(\d{1,3})\]", response.text)}
        if not used or any(n < 1 or n > len(citations) for n in used):
            return {
                "status": "withheld_unverified",
                "error": "the model's summary was withheld because its citations did not match the evidence",
                "provider": response.provider,
                "model": response.model,
            }
        return {
            "status": "ok",
            "text": response.text,
            "provider": response.provider,
            "model": response.model,
            "cited_chunk_ids": [citations[n - 1]["chunk_id"] for n in sorted(used)],
            "note": "Model-written summary. The cited passages above are the source of truth.",
        }

    def _investigate(
        self,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        top_k_per_question: int = 4,
        max_subquestions: int = 6,
    ) -> dict[str, Any]:
        interpretation = interpret_question(query)
        subquestions = plan_subquestions(query, max_subquestions=max_subquestions)
        per_question = max(1, min(top_k_per_question, MAX_TOP_K_PER_QUESTION))

        selected: dict[str, EvidenceItem] = {}
        rejected: dict[str, tuple[EvidenceItem, str]] = {}
        rounds: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []

        for subquestion in subquestions:
            outcome = self.backend.search(
                subquestion.retrieval_query,
                filters=filters,
                top_k=per_question,
            )
            metadata = outcome.get("retrieval_metadata") or {}
            errors.extend(metadata.get("errors") or [])
            retrieved_trace: list[dict[str, Any]] = []
            selected_ids: list[str] = []

            for rank, result in enumerate(outcome.get("results") or [], start=1):
                item, relevant, reason = evaluate_result(result, subquestion)
                retrieved_trace.append(
                    {
                        "rank": rank,
                        "chunk_id": item.chunk_id,
                        "doc_id": item.doc_id,
                        "title": item.title,
                        "section_heading": item.section_heading,
                        "score": item.score,
                        "score_type": item.score_type,
                        "claim_status": item.claim_status,
                        "evidence_grade": item.evidence_grade,
                        "support_label": item.support_label,
                        "coverage": round(item.coverage, 4),
                        "matched_terms": item.matched_terms,
                        "selected": relevant,
                        "rejection_reason": reason,
                        "text_preview": item.text[:240],
                    }
                )
                if relevant:
                    selected_ids.append(item.chunk_id)
                    existing = selected.get(item.chunk_id)
                    if existing is None:
                        selected[item.chunk_id] = item
                    else:
                        existing.retrieved_by = sorted(
                            set(existing.retrieved_by + item.retrieved_by)
                        )
                        existing.matched_terms = sorted(
                            set(existing.matched_terms + item.matched_terms)
                        )
                        existing.coverage = max(existing.coverage, item.coverage)
                    rejected.pop(item.chunk_id, None)
                elif item.chunk_id not in selected:
                    previous = rejected.get(item.chunk_id)
                    if previous is None:
                        rejected[item.chunk_id] = (item, reason or "not_relevant")
                    else:
                        previous[0].retrieved_by = sorted(
                            set(previous[0].retrieved_by + item.retrieved_by)
                        )

            rounds.append(
                {
                    "subquestion_id": subquestion.id,
                    "question": subquestion.question,
                    "retrieval_query": subquestion.retrieval_query,
                    "status": "evidence_found" if selected_ids else "no_selected_evidence",
                    "selected_chunk_ids": selected_ids,
                    "retrieved": retrieved_trace,
                    "retrieval_metadata": {
                        "normalized_query": metadata.get("normalized_query"),
                        "params": metadata.get("params", {}),
                        "stage_counts": metadata.get("stage_counts", {}),
                        "embedding_model": metadata.get("embedding_model"),
                        "errors": metadata.get("errors", []),
                    },
                }
            )

        selected_items = sorted(selected.values(), key=self._priority)
        rejected_items = [item for item, _reason in rejected.values()]
        conflicts = detect_conflicts(selected_items)
        confirmed = [item for item in selected_items if item.support_label == "confirmed"]
        reported = [item for item in selected_items if item.support_label == "reported"]
        needs_evidence = [
            item for item in selected_items if item.support_label == "needs_evidence"
        ]

        answer_facts = self._facts(confirmed, "confirmed", MAX_ANSWER_FACTS)
        answer_reported = self._facts(reported, "reported", MAX_ANSWER_FACTS)

        no_evidence_questions = [
            round_["question"]
            for round_ in rounds
            if round_["status"] == "no_selected_evidence"
        ]
        gaps = self._evidence_gaps(no_evidence_questions, needs_evidence)
        limitations = self._limitations(selected_items)
        uncertainties = self._uncertainties(gaps, selected_items, conflicts)
        interpretations = self._interpretations(
            interpretation, len(selected_items), conflicts, selected_items
        )
        strengths = self._strengths(selected_items)

        if not selected_items:
            status = "insufficient_evidence"
        elif conflicts or all(item.support_label == "needs_evidence" for item in selected_items):
            status = "partial"
        else:
            status = "answered"

        answer = self._answer(
            question=str(interpretation["normalized"]),
            status=status,
            confirmed=answer_facts,
            reported=answer_reported,
            interpretations=interpretations,
            conflicts=conflicts,
            limitations=limitations,
            gaps=gaps,
        )

        # Selected evidence also informs the assessment, limitations and gaps, so every
        # selected passage is available as a citation with its original chunk text.
        citations = [self._citation(item) for item in selected_items]

        cross_checks = self._cross_checks(
            answer_facts, answer_reported, interpretations, selected_items
        )
        first_metadata = rounds[0]["retrieval_metadata"] if rounds else {}
        model = {
            "synthesis": "deterministic_extractive",
            "llm_used": False,
            "answer_model": None,
            "embedding_model": self._embedding_model(rounds),
            "retrieval_method": "hybrid_dense_bm25_weighted_rrf",
            "note": (
                "Factual statements are verbatim selected excerpts; interpretations are "
                "explicitly labelled and are not source claims."
            ),
        }

        trace = {
            "workflow": [
                "interpret_question",
                "plan_subquestions",
                "retrieve_evidence",
                "select_or_reject_evidence",
                "cross_check_claims",
                "detect_conflicts",
                "assess_evidence_gaps",
                "synthesize_extractive_answer",
            ],
            "policy": [
                "Technology tags are not used as evidence of expertise.",
                "Coursework is not counted as professional experience.",
                "Prototype and experiment evidence is not called production.",
                "Metrics and responsibilities are not generated beyond retrieved excerpts.",
                "Absence of a passage is not proof that an experience did not occur.",
            ],
            "questions_investigated": [subquestion.as_dict() for subquestion in subquestions],
            "retrieval_rounds": rounds,
            "evidence_selected": [item.as_dict() for item in selected_items],
            "evidence_rejected": [
                {"reason": reason, "evidence": item.as_dict()}
                for item, reason in rejected.values()
            ],
            "cross_checks": cross_checks,
            "conflicts": conflicts,
            "remaining_uncertainties": uncertainties,
            "notes": {
                "cross_check_limit": (
                    "Cross-checks compare provenance and lexical support. They do not "
                    "verify truth or entailment."
                ),
                "selection_rule": (
                    "A retrieved chunk is selected only when specific question terms "
                    "cover at least 0.2 of its vocabulary and at least one specific term "
                    "matches."
                ),
                "retrieval_errors": errors,
                "first_round_metadata": first_metadata,
            },
        }

        return {
            "status": status,
            "question": query,
            "answer": answer,
            "interpretation": interpretation,
            "confirmed_facts": answer_facts,
            "reported_claims": answer_reported,
            "interpretations": interpretations,
            "citations": citations,
            "assessment": {
                "strengths": strengths,
                "limitations": limitations,
                "evidence_gaps": gaps,
            },
            "evidence": {
                "selected": [item.as_dict() for item in selected_items],
                "rejected": [
                    {"reason": reason, "evidence": item.as_dict()}
                    for item, reason in rejected.values()
                ],
            },
            "trace": trace,
            "model": model,
            "counts": {
                "subquestions": len(subquestions),
                "retrieved_results": sum(len(round_["retrieved"]) for round_ in rounds),
                "evidence_selected": len(selected_items),
                "evidence_rejected": len(rejected_items),
                "conflicts": len(conflicts),
            },
        }

    def _priority(self, item: EvidenceItem) -> tuple[int, int, float, str]:
        return (
            _LABEL_PRIORITY.get(item.support_label, 9),
            _GRADE_PRIORITY.get(item.evidence_grade, 9),
            -item.coverage,
            item.chunk_id,
        )

    def _facts(
        self, items: list[EvidenceItem], kind: str, limit: int
    ) -> list[dict[str, Any]]:
        facts: list[dict[str, Any]] = []
        for item in items[:limit]:
            terms = item.matched_terms or research_terms(item.title, item.section_heading)
            passage, truncated = excerpt(item.text, terms)
            facts.append(
                {
                    "statement": passage,
                    "support": "verbatim_excerpt",
                    "kind": kind,
                    "chunk_id": item.chunk_id,
                    "doc_id": item.doc_id,
                    "title": item.title,
                    "section_path": item.section_path,
                    "section_heading": item.section_heading,
                    "source_path": item.source_path,
                    "source_url": item.source_url,
                    "claim_status": item.claim_status,
                    "evidence_grade": item.evidence_grade,
                    "scope_warnings": list(item.scope_warnings),
                    "excerpt_truncated": truncated,
                    "marker": f"[chunk:{item.chunk_id}]",
                }
            )
        return facts

    def _citation(self, item: EvidenceItem) -> dict[str, Any]:
        return {
            "marker": f"[chunk:{item.chunk_id}]",
            "chunk_id": item.chunk_id,
            "doc_id": item.doc_id,
            "title": item.title,
            "section_path": item.section_path,
            "section_heading": item.section_heading,
            "locator": item.locator,
            "source_path": item.source_path,
            "source_url": item.source_url,
            "urls": list(item.urls),
            "passage": item.text,
            "claim_status": item.claim_status,
            "evidence_grade": item.evidence_grade,
            "support_label": item.support_label,
            "scope_warnings": list(item.scope_warnings),
            "retrieved_by": list(item.retrieved_by),
        }

    def _evidence_gaps(
        self, no_evidence_questions: list[str], needs_evidence: list[EvidenceItem]
    ) -> list[str]:
        gaps = [
            f"No selected passage supported the subquestion: {question}"
            for question in no_evidence_questions
        ]
        for item in needs_evidence[:8]:
            gaps.append(
                f"Claim marked needs_evidence in “{item.title}” "
                f"({item.section_heading or item.locator or item.chunk_id})."
            )
        if not gaps:
            gaps.append(
                "No missing-evidence marker was found among selected passages; this is "
                "not proof that the corpus covers every relevant experience."
            )
        return gaps

    def _limitations(self, selected: list[EvidenceItem]) -> list[str]:
        limitations: list[str] = []
        if any(item.claim_status == "user_provided" for item in selected):
            limitations.append(
                "Some cited passages are user-provided claims and are not independently "
                "verified in the corpus."
            )
        if any(item.claim_status == "needs_evidence" for item in selected):
            limitations.append(
                "Some cited passages are marked as needing evidence and are not used as "
                "confirmed facts."
            )
        if any(item.evidence_grade == "coursework" for item in selected):
            limitations.append(
                "Coursework evidence is present and is not counted as professional experience."
            )
        if any(item.evidence_grade in {"prototype", "experiment"} for item in selected):
            limitations.append(
                "Prototype or experiment evidence is present and is not treated as a "
                "production deployment."
            )
        if selected and not any(item.claim_status == "verified" for item in selected):
            limitations.append(
                "No selected document is marked verified, so the answer contains no "
                "independently verified facts."
            )
        limitations.extend(
            [
                "Technology metadata is not treated as evidence of expertise.",
                "The answer is extractive; it does not add metrics, responsibilities or "
                "production claims beyond the cited excerpts.",
            ]
        )
        return limitations

    def _uncertainties(
        self,
        gaps: list[str],
        selected: list[EvidenceItem],
        conflicts: list[dict[str, Any]],
    ) -> list[str]:
        uncertainties = list(gaps)
        for conflict in conflicts:
            uncertainties.append(
                "Unresolved potential conflict between "
                f"{conflict['left']['doc_id']} and {conflict['right']['doc_id']}."
            )
        if selected and not any(item.claim_status == "verified" for item in selected):
            uncertainties.append("No selected passage has verified claim status.")
        uncertainties.append(
            "The corpus cannot prove that an undocumented experience did not happen."
        )
        return list(dict.fromkeys(uncertainties))

    def _interpretations(
        self,
        interpretation: dict[str, object],
        selected_count: int,
        conflicts: list[dict[str, Any]],
        selected: list[EvidenceItem],
    ) -> list[dict[str, Any]]:
        if selected_count == 0:
            return []
        labels = ", ".join(str(label) for label in interpretation.get("intent_labels", []))
        statements: list[dict[str, Any]] = [
            {
                "statement": (
                    "The selected evidence is relevant to "
                    f"{labels or 'the question'}, but it does not by itself establish "
                    "proficiency, seniority, impact, or role scope."
                ),
                "basis": "coverage_of_selected_evidence",
                "verified": False,
                "evidence_chunk_ids": [],
            }
        ]
        if conflicts:
            ids: list[str] = []
            for conflict in conflicts:
                ids.extend([conflict["left"]["chunk_id"], conflict["right"]["chunk_id"]])
            statements.append(
                {
                    "statement": (
                        "The selected passages contain a possible contradiction. This "
                        "agent flags the conflict for review and does not choose a side."
                    ),
                    "basis": "potential_negation_conflict",
                    "verified": False,
                    "evidence_chunk_ids": list(dict.fromkeys(ids)),
                }
            )
        if selected and all(item.support_label == "needs_evidence" for item in selected):
            statements.append(
                {
                    "statement": (
                        "The retrieved material is itself marked as needing evidence, so "
                        "it supports a research lead rather than a conclusion."
                    ),
                    "basis": "claim_status",
                    "verified": False,
                    "evidence_chunk_ids": [item.chunk_id for item in selected],
                }
            )
        return statements

    def _strengths(self, selected: list[EvidenceItem]) -> list[dict[str, Any]]:
        strengths: list[dict[str, Any]] = []
        for item in selected:
            if item.support_label == "needs_evidence":
                continue
            if item.evidence_grade in {"coursework", "reference"}:
                continue
            strengths.append(
                {
                    "statement": (
                        f"Corpus contains {item.evidence_grade}-graded work titled "
                        f"“{item.title}” with a {item.claim_status} claim status."
                    ),
                    "evidence_chunk_ids": [item.chunk_id],
                    "verification": item.claim_status,
                    "scope_warnings": list(item.scope_warnings),
                }
            )
            if len(strengths) >= 5:
                break
        return strengths

    def _cross_checks(
        self,
        confirmed: list[dict[str, Any]],
        reported: list[dict[str, Any]],
        interpretations: list[dict[str, Any]],
        selected: list[EvidenceItem],
    ) -> list[dict[str, Any]]:
        by_id = {item.chunk_id: item for item in selected}
        checks: list[dict[str, Any]] = []
        for ref, claims in (("confirmed_facts", confirmed), ("reported_claims", reported)):
            for index, claim in enumerate(claims):
                item = by_id.get(claim["chunk_id"])
                checks.append(
                    {
                        "claim_ref": f"{ref}[{index}]",
                        "chunk_id": claim["chunk_id"],
                        "check": "excerpt_matches_cited_passage",
                        "document_supports_excerpt": bool(
                            item and claim["statement"] in item.text
                        ),
                        "independent_verification": claim["claim_status"] == "verified",
                        "result": "confirmed" if claim["claim_status"] == "verified" else "reported_only",
                        "scope_warnings": claim["scope_warnings"],
                    }
                )
        for index, interpretation in enumerate(interpretations):
            checks.append(
                {
                    "claim_ref": f"interpretations[{index}]",
                    "chunk_id": None,
                    "check": "interpretation_is_not_a_source_claim",
                    "document_supports_excerpt": False,
                    "independent_verification": False,
                    "result": "labelled_interpretation",
                    "scope_warnings": [],
                }
            )
        return checks

    def _embedding_model(self, rounds: list[dict[str, Any]]) -> str | None:
        if not rounds:
            return None
        metadata = rounds[0].get("retrieval_metadata") or {}
        return metadata.get("embedding_model")

    def _answer(
        self,
        *,
        question: str,
        status: str,
        confirmed: list[dict[str, Any]],
        reported: list[dict[str, Any]],
        interpretations: list[dict[str, Any]],
        conflicts: list[dict[str, Any]],
        limitations: list[str],
        gaps: list[str],
    ) -> str:
        lines = [f"Evidence brief: {question}", ""]
        if status == "insufficient_evidence":
            lines.extend(
                [
                    INSUFFICIENT_ANSWER,
                    "No retrieved passage had enough specific overlap with the question "
                    "to support an answer.",
                ]
            )
        else:
            lines.append("Confirmed facts (documents marked verified)")
            if confirmed:
                for fact in confirmed:
                    lines.append(self._fact_line(fact))
            else:
                lines.append("- None found.")

            if reported:
                lines.extend(["", "Reported claims (user-provided; not independently verified)"])
                for fact in reported:
                    lines.append(self._fact_line(fact))

        if interpretations:
            lines.extend(["", "Reasonable interpretation (not a source claim)"])
            for interpretation in interpretations:
                lines.append(f"- {interpretation['statement']}")

        if conflicts:
            lines.extend(["", "Cross-check warning (unresolved)"])
            for conflict in conflicts:
                lines.append(
                    "- Possible contradiction between "
                    f"`{conflict['left']['doc_id']}` and `{conflict['right']['doc_id']}` "
                    f"[chunk:{conflict['left']['chunk_id']}] "
                    f"[chunk:{conflict['right']['chunk_id']}]."
                )

        lines.extend(["", "Limitations"])
        lines.extend(f"- {item}" for item in limitations)

        lines.extend(["", "Evidence gaps"])
        lines.extend(f"- {item}" for item in gaps)
        return "\n".join(lines)

    def _fact_line(self, fact: dict[str, Any]) -> str:
        section = fact["section_heading"] or fact["locator"] or "section"
        suffix = "…" if fact["excerpt_truncated"] else ""
        return (
            f"- “{fact['statement']}{suffix}” — {fact['title']}, {section} "
            f"({fact['evidence_grade']}; {fact['claim_status']}) {fact['marker']}"
        )
