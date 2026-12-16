from __future__ import annotations

from searchme_kb.agent.analysis import detect_conflicts, evaluate_result
from searchme_kb.agent.plan import interpret_question, plan_subquestions, research_terms
from searchme_kb.agent.types import EvidenceItem, ResearchSubquestion


def evidence(chunk_id: str, doc_id: str, text: str) -> EvidenceItem:
    return EvidenceItem(
        chunk_id=chunk_id,
        doc_id=doc_id,
        title=doc_id,
        section_path="",
        section_heading="",
        locator="",
        source_path="",
        source_url=None,
        urls=[],
        text=text,
        claim_status="verified",
        evidence_grade="production",
        doc_type="project",
        score=1.0,
        fused_score=1.0,
        score_type="fused_rrf",
    )


def test_planner_interprets_multi_intent_question_and_caps_subquestions():
    interpretation = interpret_question(
        "Why would Rusty be a strong candidate for a search engineering role?"
    )
    assert "candidate_fit" in interpretation["intents"]
    assert "retrieval_ranking" in interpretation["intents"]

    questions = plan_subquestions(
        "Why would Rusty be a strong candidate for a search engineering role?",
        max_subquestions=4,
    )
    assert len(questions) == 4
    assert questions[0].id == "q1"
    assert questions[0].focus == "direct"
    assert len({question.id for question in questions}) == 4


def test_planner_does_not_add_specialized_questions_for_unknown_topic():
    questions = plan_subquestions("What is Rusty's favorite color?")
    assert len(questions) == 1
    assert questions[0].focus == "direct"


def test_research_terms_drop_candidate_scaffolding():
    assert research_terms("Why would Rusty be a strong candidate?") == []
    assert "retrieval" in research_terms("What retrieval work is documented?")


def test_history_is_framing_not_a_specific_evidence_term():
    terms = research_terms("What is Rusty's salary history?")
    assert "history" not in terms
    assert terms == ["salary"]


def test_passage_matching_only_history_is_rejected():
    subquestion = ResearchSubquestion(
        id="q1",
        question="What is Rusty's salary history?",
        retrieval_query="What is Rusty's salary history?",
        rationale="Direct question.",
        focus="direct",
    )
    result = {
        "chunk_id": "chunk-a",
        "doc_id": "experience.example",
        "text": "No code or review history was supplied for this project.",
        "claim_status": "user_provided",
        "evidence_grade": "production",
        "doc_type": "professional_experience",
        "score": 1.0,
    }
    _item, selected, reason = evaluate_result(result, subquestion)
    assert selected is False
    assert reason == "low_specific_query_overlap"


def test_conflict_detector_flags_opposing_negation_across_documents():
    left = evidence(
        "chunk-a",
        "project.alpha",
        "Rusty built the Alpha search retrieval service in production.",
    )
    right = evidence(
        "chunk-b",
        "project.beta",
        "Rusty did not build the Alpha search retrieval service.",
    )
    conflicts = detect_conflicts([left, right])
    assert len(conflicts) == 1
    assert conflicts[0]["type"] == "potential_negation_conflict"
    assert conflicts[0]["resolution"] == "unresolved"
    assert conflicts[0]["left"]["doc_id"] == "project.alpha"


def test_conflict_detector_ignores_same_document_and_unrelated_text():
    left = evidence("chunk-a", "project.alpha", "Alpha improved retrieval latency.")
    same_doc = evidence("chunk-a2", "project.alpha", "Alpha did not improve retrieval latency.")
    unrelated = evidence("chunk-c", "project.gamma", "A design document describes onboarding.")
    assert detect_conflicts([left, same_doc, unrelated]) == []


def test_conflict_detector_does_not_treat_two_absence_statements_as_conflict():
    left = evidence(
        "chunk-a",
        "technologies.tools",
        "No production Go, Rust, or TypeScript service work is claimed.",
    )
    right = evidence(
        "chunk-b",
        "narrative.gaps",
        "Production ownership in Go, Rust or TypeScript services.",
    )
    assert detect_conflicts([left, right]) == []
