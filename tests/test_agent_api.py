from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import write_doc
from searchme_kb.api import create_app
from searchme_kb.embeddings import build_embedder
from searchme_kb.pipeline import ingest
from searchme_kb.rag.grounding import INSUFFICIENT_ANSWER
from searchme_kb.rag.service import RAGService


def make_corpus(root: Path) -> None:
    write_doc(
        root,
        "alpha.md",
        "# Alpha\n\nRusty built the Alpha search retrieval service in production. "
        "The system combined BM25 and dense ranking.\n",
        doc_id="project.alpha",
        title="Alpha Search Service",
        claim_status="verified",
        evidence_grade="production",
    )
    write_doc(
        root,
        "beta.md",
        "# Beta\n\nRusty did not build the Alpha search retrieval service in production. "
        "This note says no production deployment was verified.\n",
        doc_id="project.beta",
        title="Beta Review Note",
        claim_status="user_provided",
        evidence_grade="prototype",
    )
    write_doc(
        root,
        "llm-verified.md",
        "# LLM service\n\nAn LLM application served retrieval summaries from support articles.\n",
        doc_id="project.llm-verified",
        title="LLM Summary Service",
        claim_status="verified",
        evidence_grade="production",
    )
    write_doc(
        root,
        "llm-prototype.md",
        "# LLM prototype\n\nA prototype LLM application generated answers for a personal experiment.\n",
        doc_id="project.llm-prototype",
        title="LLM Prototype",
        claim_status="user_provided",
        evidence_grade="prototype",
    )
    write_doc(
        root,
        "llm-course.md",
        "# Coursework\n\nAn LLM coursework project wrote a retrieval report but was not deployed.\n",
        doc_id="education.llm-course",
        title="LLM Coursework",
        doc_type="education",
        claim_status="user_provided",
        evidence_grade="coursework",
    )
    write_doc(
        root,
        "llm-tools.md",
        "# Inventory\n\nLLM, retrieval, ranking and Python are tools listed in an inventory.\n",
        doc_id="technologies.llm-tools",
        title="Tool Inventory",
        doc_type="technology",
        claim_status="user_provided",
        evidence_grade="personal",
    )
    write_doc(
        root,
        "gap.md",
        "# Gap\n\nThe Kubernetes operator claim needs evidence and is missing a source.\n",
        doc_id="narrative.gap",
        title="Known Gap",
        doc_type="narrative",
        claim_status="needs_evidence",
        evidence_grade="experiment",
    )
    tech_only = write_doc(
        root,
        "tech-only.md",
        "# Backend\n\nA backend service was deployed for an internal workflow.\n",
        doc_id="project.tech-only",
        title="Backend Work",
        claim_status="user_provided",
        evidence_grade="prototype",
    )
    tech_only.write_text(
        tech_only.read_text(encoding="utf-8").replace(
            "visibility: public\n",
            "visibility: public\ntechnologies:\n  - Terraform\n",
        ),
        encoding="utf-8",
    )


@pytest.fixture
def agent_client(tmp_path, settings, store, ledger):
    root = tmp_path / "knowledge"
    root.mkdir()
    make_corpus(root)
    ingest(root, settings=settings, store=store, ledger=ledger, include_private=True)
    service = RAGService(settings, store, build_embedder(settings), knowledge_dir=str(root))
    client = TestClient(create_app(settings=settings, service=service))
    return client, root


def test_agent_page_is_available(agent_client):
    client, _ = agent_client
    response = client.get("/agent")
    assert response.status_code == 200
    assert "Investigation trace" in response.text
    assert "/api/agent/investigate" in response.text


def test_agent_returns_observable_trace_and_separates_claim_status(agent_client):
    client, _ = agent_client
    response = client.post(
        "/api/agent/investigate",
        json={"query": "What evidence demonstrates experience building LLM applications?"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"answered", "partial"}
    assert body["answer"]
    assert body["confirmed_facts"] or body["reported_claims"]
    assert body["citations"]
    assert body["trace"]["questions_investigated"]
    assert body["trace"]["retrieval_rounds"]
    assert body["trace"]["evidence_selected"]
    assert "evidence_rejected" in body["trace"]
    assert body["trace"]["remaining_uncertainties"]
    assert body["assessment"]["limitations"]
    assert body["assessment"]["evidence_gaps"]
    assert body["model"]["llm_used"] is False

    confirmed_docs = {fact["doc_id"] for fact in body["confirmed_facts"]}
    reported_docs = {fact["doc_id"] for fact in body["reported_claims"]}
    assert "project.llm-verified" in confirmed_docs
    assert "project.llm-prototype" in reported_docs
    assert all(fact["support"] == "verbatim_excerpt" for fact in body["confirmed_facts"])
    assert "project.llm-verified" not in {
        fact["doc_id"]
        for fact in body["reported_claims"]
        if fact["claim_status"] == "verified"
    }
    limitations = " ".join(body["assessment"]["limitations"]).lower()
    assert "coursework" in limitations
    assert "prototype" in limitations
    assert all("LLM Coursework" not in item["statement"] for item in body["assessment"]["strengths"])
    selected_ids = {item["doc_id"] for item in body["evidence"]["selected"]}
    assert "technologies.llm-tools" not in selected_ids
    rejected_ids = {
        item["evidence"]["doc_id"] for item in body["trace"]["evidence_rejected"]
    }
    assert "technologies.llm-tools" in rejected_ids


def test_agent_flags_conflicting_evidence_without_resolving_it(agent_client):
    client, _ = agent_client
    body = client.post(
        "/api/agent/investigate",
        json={"query": "Did Rusty build the Alpha search retrieval service?"},
    ).json()
    assert body["status"] == "partial"
    assert body["trace"]["conflicts"]
    conflict = body["trace"]["conflicts"][0]
    assert conflict["resolution"] == "unresolved"
    assert {conflict["left"]["doc_id"], conflict["right"]["doc_id"]} == {
        "project.alpha",
        "project.beta",
    }
    assert "possible contradiction" in body["answer"].lower()
    assert any(
        "conflict" in item.lower() for item in body["trace"]["remaining_uncertainties"]
    )


def test_agent_returns_insufficient_for_unsupported_question(agent_client):
    client, _ = agent_client
    body = client.post(
        "/api/agent/investigate",
        json={"query": "What is Rusty's salary at Google?"},
    ).json()
    assert body["status"] == "insufficient_evidence"
    assert INSUFFICIENT_ANSWER in body["answer"]
    assert body["confirmed_facts"] == []
    assert body["reported_claims"] == []
    assert body["citations"] == []
    assert "$" not in body["answer"]
    assert body["assessment"]["evidence_gaps"]


def test_agent_returns_insufficient_for_thin_context(agent_client):
    client, _ = agent_client
    body = client.post(
        "/api/agent/investigate",
        json={"query": "What evidence shows Rusty operating a quantum error correction lab?"},
    ).json()
    assert body["status"] == "insufficient_evidence"
    assert body["citations"] == []
    assert body["trace"]["evidence_selected"] == []
    assert all(
        round_["status"] == "no_selected_evidence"
        for round_ in body["trace"]["retrieval_rounds"]
    )


def test_technology_metadata_is_not_treated_as_evidence(agent_client):
    client, _ = agent_client
    body = client.post(
        "/api/agent/investigate",
        json={"query": "Does Rusty have Terraform expertise?"},
    ).json()
    assert body["status"] == "insufficient_evidence"
    assert body["trace"]["evidence_selected"] == []
    assert "project.tech-only" not in body["answer"]


def test_agent_surfaces_needs_evidence_claims_as_gaps(agent_client):
    client, _ = agent_client
    body = client.post(
        "/api/agent/investigate",
        json={"query": "What technical gaps should an interviewer investigate?"},
    ).json()
    gaps = " ".join(body["assessment"]["evidence_gaps"]).lower()
    assert "needs_evidence" in gaps
    assert any(
        "no selected passage" in gap.lower()
        for gap in body["assessment"]["evidence_gaps"]
    )
