from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import write_doc
from searchme_kb.api import create_app
from searchme_kb.config import Settings
from searchme_kb.embeddings import build_embedder
from searchme_kb.pipeline import ingest
from searchme_kb.rag.grounding import INSUFFICIENT_ANSWER
from searchme_kb.rag.llm import UnavailableLLM
from searchme_kb.rag.service import RAGService

BODY_ALPHA = (
    "# Retrieval\n\n"
    "Alpha hybrid retrieval combines dense vectors and BM25 keyword scoring.\n\n"
    "# Ranking\n\n"
    "Reciprocal rank fusion merges ranked result lists from both retrievers.\n"
)
BODY_BETA = (
    "# Signals\n\n"
    "Beta popularity signals include sys_view_count and helpful_count.\n"
)
BODY_PRIVATE = "# Private\n\nprivateomega should never be returned to public callers.\n"


class ScriptedLLM:
    provider = "fake"
    model = "fake-answer"

    def __init__(self, builder=None):
        self.builder = builder or (
            lambda ids: f"Hybrid retrieval combines dense vectors and BM25 keyword scoring [chunk:{ids[0]}]."
        )
        self.calls: list[str] = []

    def complete(self, *, system, user, temperature=None, max_tokens=None):
        from searchme_kb.rag.llm import LLMResponse

        self.calls.append(user)
        ids = re.findall(r"chunk_id=([A-Za-z0-9_.:-]+)", user)
        text = self.builder(ids) if ids else "INSUFFICIENT_EVIDENCE"
        return LLMResponse(
            text=text,
            model=self.model,
            provider=self.provider,
            usage={"total_tokens": 12},
        )


def make_root(tmp_path: Path) -> Path:
    root = tmp_path / "knowledge"
    root.mkdir()
    alpha = write_doc(
        root,
        "alpha.md",
        BODY_ALPHA,
        doc_id="project.alpha",
        title="Alpha Retrieval",
        doc_type="project",
        claim_status="verified",
    )
    alpha.write_text(
        alpha.read_text().replace(
            '  origin: "test fixture"\n',
            '  origin: "test fixture"\n  urls:\n    - "https://example.com/alpha"\n',
        )
    )
    write_doc(
        root,
        "beta.md",
        BODY_BETA,
        doc_id="project.beta",
        title="Beta Signals",
        doc_type="project",
    )
    private = write_doc(
        root,
        "private.md",
        BODY_PRIVATE,
        doc_id="project.private",
        title="Private Note",
        doc_type="project",
    )
    private.write_text(private.read_text().replace("visibility: public", "visibility: private"))
    return root


def build_service(settings, store, root: Path, llm) -> RAGService:
    return RAGService(
        settings,
        store,
        build_embedder(settings),
        llm=llm,
        knowledge_dir=str(root),
    )


@pytest.fixture
def api(tmp_path, settings, store, ledger):
    root = make_root(tmp_path)
    ingest(root, settings=settings, store=store, ledger=ledger, include_private=True)
    llm = ScriptedLLM()
    service = build_service(settings, store, root, llm)
    return TestClient(create_app(settings=settings, service=service)), service, llm, root, settings, store


def test_health_sources_and_projects(api):
    client, *_ = api
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["store"]["chunks"] > 0

    sources = client.get("/api/sources").json()
    ids = {source["doc_id"] for source in sources["sources"]}
    assert {"project.alpha", "project.beta"} <= ids
    assert "project.private" not in ids
    alpha = next(source for source in sources["sources"] if source["doc_id"] == "project.alpha")
    assert alpha["source_url"] == "https://example.com/alpha"

    projects = client.get("/api/projects").json()
    assert projects["count"] == 2
    detail = client.get("/api/projects/project.alpha").json()
    assert detail["doc_id"] == "project.alpha"
    assert detail["chunks"] and detail["chunks"][0]["section_heading"]
    assert client.get("/api/projects/alpha").json()["doc_id"] == "project.alpha"
    assert client.get("/api/projects/missing").status_code == 404


def test_search_returns_ranked_chunks_with_scores_and_filters(api):
    client, *_ = api
    response = client.post("/api/search", json={"query": "alpha hybrid retrieval", "top_k": 5})
    assert response.status_code == 200
    body = response.json()
    assert body["results"]
    first = body["results"][0]
    for field in (
        "chunk_id",
        "doc_id",
        "section_heading",
        "source_path",
        "source_url",
        "text",
        "score",
        "fused_score",
        "score_type",
    ):
        assert field in first
    assert body["retrieval_metadata"]["params"]["top_k"] == 5
    assert body["retrieval_metadata"]["stage_counts"]["returned"] == len(body["results"])

    filtered = client.post(
        "/api/search",
        json={"query": "popularity signals", "filters": {"doc_ids": ["project.beta"]}},
    ).json()
    assert filtered["results"]
    assert {result["doc_id"] for result in filtered["results"]} == {"project.beta"}

    empty = client.post(
        "/api/search",
        json={"query": "alpha", "filters": {"doc_types": ["professional_experience"]}},
    ).json()
    assert empty["results"] == []
    assert "project.private" not in {
        result["doc_id"]
        for result in client.post("/api/search", json={"query": "privateomega"}).json()["results"]
    }


def test_ask_response_contract_and_citations(api):
    client, _, llm, *_ = api
    response = client.post("/api/ask", json={"query": "alpha hybrid retrieval BM25"})
    assert response.status_code == 200
    body = response.json()
    for field in (
        "answer",
        "citations",
        "retrieved_chunks",
        "retrieval_metadata",
        "evidence_sufficiency",
        "model",
    ):
        assert field in body
    assert body["status"] == "answered"
    assert body["citations"]
    citation = body["citations"][0]
    assert citation["chunk_id"] and citation["doc_id"]
    assert citation["passage"]
    assert citation["source_url"] == "https://example.com/alpha"
    assert citation["section_heading"]
    assert f"[chunk:{citation['chunk_id']}]" in body["answer"]
    assert body["retrieved_chunks"][0]["text"] == citation["passage"]
    assert body["evidence_sufficiency"]["level"] in {"sufficient", "partial"}
    assert body["model"]["answer_model"] == "fake-answer"
    assert body["model"]["embedding_model"] == "hashing-64"
    assert llm.calls


def test_ask_says_when_evidence_is_insufficient(api):
    client, _, llm, *_ = api
    before = len(llm.calls)
    body = client.post("/api/ask", json={"query": "zzz quantum chromodynamics"}).json()
    assert body["status"] == "insufficient_evidence"
    assert body["answer"] == INSUFFICIENT_ANSWER
    assert body["citations"] == []
    assert body["evidence_sufficiency"]["sufficient"] is False
    assert len(llm.calls) == before


def test_ask_withholds_uncited_generated_content(tmp_path, settings, store, ledger):
    root = make_root(tmp_path)
    ingest(root, settings=settings, store=store, ledger=ledger, include_private=True)
    llm = ScriptedLLM(
        lambda ids: (
            "Unsupported claim with no citation. "
            f"Hybrid retrieval combines dense vectors and BM25 keyword scoring [chunk:{ids[0]}]."
        )
    )
    client = TestClient(
        create_app(settings=settings, service=build_service(settings, store, root, llm))
    )
    body = client.post("/api/ask", json={"query": "alpha hybrid retrieval BM25"}).json()
    assert body["status"] == "answered"
    assert "Unsupported claim" not in body["answer"]
    assert body["grounding"]["dropped_reasons"] == {"missing_citation": 1}


def test_ask_returns_503_when_answer_model_unavailable(tmp_path, settings, store, ledger):
    root = make_root(tmp_path)
    ingest(root, settings=settings, store=store, ledger=ledger, include_private=True)
    client = TestClient(
        create_app(settings=settings, service=build_service(settings, store, root, UnavailableLLM()))
    )
    response = client.post("/api/ask", json={"query": "alpha hybrid retrieval BM25"})
    assert response.status_code == 503
    assert "answer model" in response.json()["detail"]


def test_ingest_endpoint_requires_token_and_adds_documents(api, tmp_path):
    client, *_ = api
    response = client.post("/api/ingest", json={"prune": False})
    assert response.status_code == 200

    # Same root path is held by the service; add a document there.
    from conftest import write_doc

    root = Path(client.app.state.service.knowledge_dir)
    write_doc(
        root,
        "gamma.md",
        "# New\n\nGamma delta unique ingestion content.\n",
        doc_id="project.gamma",
        title="Gamma",
        doc_type="project",
    )
    body = client.post("/api/ingest", json={}).json()
    assert body["stats"]["added"] >= 1
    found = client.post("/api/search", json={"query": "gamma delta unique"}).json()
    assert "project.gamma" in {result["doc_id"] for result in found["results"]}

    client.app.state.service.settings.ingest_token = "secret"
    assert client.post("/api/ingest", json={}).status_code == 401
    assert (
        client.post("/api/ingest", json={}, headers={"X-Ingest-Token": "secret"}).status_code
        == 200
    )


def test_cors_allows_configured_frontend_origin(tmp_path, settings, store):
    from dataclasses import replace

    root = make_root(tmp_path)
    llm = ScriptedLLM()
    service = build_service(settings, store, root, llm)
    app = create_app(
        settings=replace(settings, cors_origins=("https://rusty0209.github.io",)),
        service=service,
    )
    client = TestClient(app)
    response = client.options(
        "/api/search",
        headers={
            "Origin": "https://rusty0209.github.io",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://rusty0209.github.io"
