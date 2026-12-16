"""Semantic embeddings, collection metadata, mismatch detection and lexical fallback.

A fake ``sentence_transformers`` module stands in for the real model, so these tests are
offline and fast. A real-model test is opt-in (RUN_MODEL_TESTS=1).
"""

from __future__ import annotations

import dataclasses
import os
import sys
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import write_doc
from searchme_kb.api import create_app
from searchme_kb.embeddings import (
    DEFAULT_SEMANTIC_MODEL,
    EmbeddingUnavailable,
    HashingEmbedder,
    SentenceTransformerEmbedder,
    UnavailableEmbedder,
    build_embedder,
    build_embedder_or_fallback,
    resolve_model_name,
)
from searchme_kb.pipeline import ingest
from searchme_kb.rag.service import RAGService
from searchme_kb.store import EmbeddingMismatchError, InMemoryVectorStore

CONCEPTS = {
    "car": 0, "automobile": 0, "vehicle": 0,
    "doctor": 1, "physician": 1, "clinic": 1,
    "retrieval": 2, "search": 2, "ranking": 2,
}


class FakeEncoder:
    """Tiny concept-space encoder: synonyms share a dimension, so similarity is semantic."""

    def __init__(self, name):
        self.name = name

    def get_embedding_dimension(self):
        return 4

    def encode(self, texts, normalize_embeddings=True, batch_size=32, show_progress_bar=False):
        out = []
        for text in texts:
            vec = [0.0, 0.0, 0.0, 0.01]
            for word in text.lower().replace(".", " ").split():
                if word in CONCEPTS:
                    vec[CONCEPTS[word]] += 1.0
            norm = sum(v * v for v in vec) ** 0.5
            out.append([v / norm for v in vec])
        return out


@pytest.fixture
def fake_st(monkeypatch):
    module = types.ModuleType("sentence_transformers")
    module.SentenceTransformer = FakeEncoder
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    return module


def st_settings(settings, **kw):
    return dataclasses.replace(
        settings, embedding_provider="sentence-transformers", embedding_model="all-MiniLM-L6-v2",
        rate_limit_enabled=False, **kw,
    )


@pytest.fixture
def corpus(tmp_path: Path) -> Path:
    root = tmp_path / "kb"
    root.mkdir()
    write_doc(root, "cars.md", "# Vehicles\n\nThe automobile industry builds each vehicle in a plant.\n", doc_id="doc.cars", title="Cars", doc_type="project")
    write_doc(root, "health.md", "# Clinic\n\nA physician runs the clinic and sees patients daily.\n", doc_id="doc.health", title="Health", doc_type="project")
    return root


# --- configuration --------------------------------------------------------------------


def test_minilm_alias_and_default_resolution():
    assert resolve_model_name("all-MiniLM-L6-v2") == DEFAULT_SEMANTIC_MODEL
    assert resolve_model_name("ALL-MINILM-L6-V2") == DEFAULT_SEMANTIC_MODEL
    assert resolve_model_name("") == DEFAULT_SEMANTIC_MODEL
    assert resolve_model_name("hashing-256") == DEFAULT_SEMANTIC_MODEL
    assert resolve_model_name("BAAI/bge-small-en-v1.5") == "BAAI/bge-small-en-v1.5"


def test_embedder_needs_no_api_key_and_reports_dimensions(settings, fake_st, monkeypatch):
    for name in ("EMBEDDING_API_KEY", "OPENAI_API_KEY", "HF_TOKEN", "LLM_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    embedder = build_embedder(st_settings(settings))
    assert isinstance(embedder, SentenceTransformerEmbedder)
    assert embedder.model == DEFAULT_SEMANTIC_MODEL and embedder.dim == 4
    vector = embedder.embed(["automobile"])[0]
    assert len(vector) == 4


def test_model_is_configurable(settings, fake_st):
    cfg = st_settings(settings)
    cfg = dataclasses.replace(cfg, embedding_model="BAAI/bge-small-en-v1.5")
    assert build_embedder(cfg).model == "BAAI/bge-small-en-v1.5"


def test_missing_package_degrades_instead_of_crashing(settings, monkeypatch):
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)  # forces ImportError
    cfg = st_settings(settings)
    with pytest.raises(EmbeddingUnavailable):
        build_embedder(cfg)
    fallback = build_embedder_or_fallback(cfg)
    assert isinstance(fallback, UnavailableEmbedder) and fallback.dim == 0
    with pytest.raises(EmbeddingUnavailable):
        fallback.embed(["x"])


def test_failed_model_load_degrades(settings, monkeypatch):
    module = types.ModuleType("sentence_transformers")

    def boom(_name):
        raise OSError("disk full")

    module.SentenceTransformer = boom
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    assert isinstance(build_embedder_or_fallback(st_settings(settings)), UnavailableEmbedder)


# --- semantic retrieval ---------------------------------------------------------------


def make_service(cfg, store, corpus):
    embedder = build_embedder(cfg)
    ingest(corpus, settings=cfg, store=store, embedder=embedder, include_private=False)
    return RAGService(cfg, store, embedder, knowledge_dir=str(corpus))


def test_dense_finds_synonyms_that_bm25_cannot(settings, fake_st, corpus):
    cfg = st_settings(settings, min_term_coverage=0.0)
    service = make_service(cfg, InMemoryVectorStore(), corpus)
    lexical = service.retriever.search("car", mode="keyword")
    dense = service.retriever.search("car", mode="semantic")
    hybrid = service.retriever.search("car", mode="hybrid")
    assert lexical.chunks == []  # no shared word, BM25 finds nothing
    assert dense.chunks[0].record.doc_id == "doc.cars"
    assert hybrid.chunks[0].record.doc_id == "doc.cars"
    assert hybrid.metadata["retrieval_strategy"] == "hybrid_rrf"
    assert hybrid.metadata["embedding_model"] == DEFAULT_SEMANTIC_MODEL


def test_hybrid_keeps_exact_keyword_matches(settings, fake_st, corpus):
    cfg = st_settings(settings)
    service = make_service(cfg, InMemoryVectorStore(), corpus)
    outcome = service.retriever.search("patients", mode="hybrid")
    assert outcome.chunks[0].record.doc_id == "doc.health"
    assert outcome.chunks[0].sparse_rank == 1


# --- collection metadata and mismatch -------------------------------------------------


def test_collection_records_model_and_dimension_in_payloads(settings, fake_st, corpus):
    store = InMemoryVectorStore()
    make_service(st_settings(settings), store, corpus)
    assert store.dim == 4 and store.model == DEFAULT_SEMANTIC_MODEL
    assert {p["embedding_model"] for p in store.payloads()} == {DEFAULT_SEMANTIC_MODEL}


def test_ingest_refuses_a_different_model_and_says_how_to_reindex(settings, fake_st, corpus):
    store = InMemoryVectorStore()
    make_service(st_settings(settings), store, corpus)
    with pytest.raises(EmbeddingMismatchError, match="reindex"):
        ingest(corpus, settings=settings, store=store, embedder=HashingEmbedder(8, "hashing-8"), force=True)
    # the existing vectors were not touched
    assert {p["embedding_model"] for p in store.payloads()} == {DEFAULT_SEMANTIC_MODEL}


def test_same_dimension_different_model_is_still_a_mismatch(settings, fake_st, corpus):
    store = InMemoryVectorStore()
    make_service(st_settings(settings), store, corpus)
    assert store.compatibility(4, "other/model") is not None
    assert store.compatibility(4, DEFAULT_SEMANTIC_MODEL) is None


def test_reset_rebuilds_with_the_new_model(settings, fake_st, corpus):
    store = InMemoryVectorStore()
    make_service(st_settings(settings), store, corpus)
    hashing = HashingEmbedder(16, "hashing-16")
    ingest(corpus, settings=settings, store=store, embedder=hashing, reset=True, include_private=False)
    assert {p["embedding_model"] for p in store.payloads()} == {"hashing-16"}
    assert store.dim == 16


def test_mismatch_falls_back_to_lexical_search_and_reports_reindex(settings, fake_st, corpus, tmp_path):
    store = InMemoryVectorStore()
    ingest(corpus, settings=settings, store=store, embedder=HashingEmbedder(8, "hashing-8"), include_private=False)
    cfg = st_settings(settings, min_term_coverage=0.0)
    service = RAGService(cfg, store, build_embedder(cfg), knowledge_dir=str(corpus))

    outcome = service.retriever.search("clinic patients")
    assert outcome.metadata["retrieval_strategy"] == "lexical_fallback"
    assert "reindex" in outcome.metadata["fallback_reason"].lower()
    assert outcome.chunks and outcome.chunks[0].record.doc_id == "doc.health"
    assert outcome.metadata["stage_counts"]["dense_hits"] == 0

    status = service.embedding_status(max_age=0)
    assert status["reindex_required"] is True and status["compatible"] is False

    client = TestClient(create_app(settings=cfg, service=service))
    assert client.post("/api/search", json={"query": "clinic patients"}).status_code == 200
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "degraded"
    assert health.json()["embedding"]["reindex_required"] is True


def test_runtime_dense_failure_falls_back_to_bm25(settings, fake_st, corpus):
    cfg = st_settings(settings)
    service = make_service(cfg, InMemoryVectorStore(), corpus)

    def broken(_texts):
        raise RuntimeError("model crashed")

    service.embedder.embed = broken
    for mode in ("hybrid", "semantic"):
        outcome = service.retriever.search("clinic patients", mode=mode)
        assert outcome.chunks and outcome.chunks[0].record.doc_id == "doc.health"
        assert outcome.metadata["retrieval_strategy"] == "lexical_fallback"
        assert outcome.metadata["errors"][0]["stage"] == "dense"


def test_unavailable_model_serves_lexical_search_and_blocks_indexing(settings, corpus):
    store = InMemoryVectorStore()
    ingest(corpus, settings=settings, store=store, include_private=False)
    before = store.count()
    broken = UnavailableEmbedder(DEFAULT_SEMANTIC_MODEL, "model not downloaded")
    cfg = st_settings(settings, min_term_coverage=0.0)
    service = RAGService(cfg, store, broken, knowledge_dir=str(corpus))

    outcome = service.retriever.search("clinic patients")
    assert outcome.metadata["retrieval_strategy"] == "lexical_fallback" and outcome.chunks
    with pytest.raises(EmbeddingUnavailable):
        service.ingest(authoritative=True)
    assert store.count() == before  # nothing was deleted by the failed sync
    assert service.embedding_status(max_age=0)["available"] is False


def test_failed_embedding_keeps_old_vectors(settings, corpus):
    store = InMemoryVectorStore()
    ingest(corpus, settings=settings, store=store, include_private=False)
    before = store.count()

    class Flaky(HashingEmbedder):
        def embed(self, texts):
            raise RuntimeError("boom")

    flaky = Flaky(settings.embedding_dim, settings.embedding_model)
    with pytest.raises(RuntimeError):
        ingest(corpus, settings=settings, store=store, embedder=flaky, authoritative=True, include_private=False)
    assert store.count() == before


def test_api_reindex_reset_and_mismatch_conflict(settings, fake_st, corpus):
    store = InMemoryVectorStore()
    ingest(corpus, settings=settings, store=store, embedder=HashingEmbedder(8, "hashing-8"), include_private=False)
    cfg = st_settings(settings)
    service = RAGService(cfg, store, build_embedder(cfg), knowledge_dir=str(corpus))
    client = TestClient(create_app(settings=cfg, service=service), raise_server_exceptions=False)

    conflict = client.post("/api/ingest", json={})
    assert conflict.status_code == 409 and "reindex" in conflict.json()["detail"].lower()

    fixed = client.post("/api/ingest", json={"reset": True})
    assert fixed.status_code == 200, fixed.text
    assert client.get("/health").json()["embedding"]["reindex_required"] is False
    assert client.get("/health").json()["status"] == "ok"


def test_startup_sync_can_auto_reindex_when_opted_in(settings, fake_st, corpus):
    store = InMemoryVectorStore()
    ingest(corpus, settings=settings, store=store, embedder=HashingEmbedder(8, "hashing-8"), include_private=False)
    cfg = st_settings(settings, auto_reindex_on_mismatch=True, auto_ingest_on_startup=True)
    service = RAGService(cfg, store, build_embedder(cfg), knowledge_dir=str(corpus))
    with TestClient(create_app(settings=cfg, service=service)) as client:
        client.app.state.sync_thread.join(timeout=30)
        assert {p["embedding_model"] for p in store.payloads()} == {DEFAULT_SEMANTIC_MODEL}
        assert client.get("/health").json()["embedding"]["reindex_required"] is False


# --- real model (opt-in) --------------------------------------------------------------


@pytest.mark.skipif(os.environ.get("RUN_MODEL_TESTS") != "1", reason="set RUN_MODEL_TESTS=1 to download MiniLM")
def test_real_minilm_is_semantic_and_384_dimensional():
    embedder = SentenceTransformerEmbedder("all-MiniLM-L6-v2")
    assert embedder.dim == 384 and embedder.model == DEFAULT_SEMANTIC_MODEL
    car, auto, doctor = embedder.embed(["a car", "an automobile", "a physician"])
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    assert dot(car, auto) > dot(car, doctor)
