"""The persistent local FAISS-backed vector store and its use by the ingestion pipeline."""
from __future__ import annotations

import dataclasses

import pytest

pytest.importorskip("numpy")

from searchme_kb.embeddings import build_embedder
from searchme_kb.ledger import Ledger
from searchme_kb.models import VectorPoint
from searchme_kb.pipeline import ingest
from searchme_kb.store import EmbeddingMismatchError, LocalVectorStore, build_store

from conftest import write_doc


def _settings(settings, tmp_path):
    return dataclasses.replace(settings, index_dir=tmp_path / "index")


def _points():
    return [
        VectorPoint(id="a", vector=[1.0, 0.0, 0.0], payload={"doc_id": "d1", "embedding_model": "m", "tags": ["x"]}),
        VectorPoint(id="b", vector=[0.0, 1.0, 0.0], payload={"doc_id": "d2", "embedding_model": "m", "tags": ["y"]}),
        VectorPoint(id="c", vector=[0.9, 0.1, 0.0], payload={"doc_id": "d1", "embedding_model": "m", "tags": ["x"]}),
    ]


def test_search_ranks_by_cosine_and_applies_filters(settings, tmp_path):
    store = LocalVectorStore(_settings(settings, tmp_path))
    store.ensure(3, "m")
    store.upsert(_points())
    hits = store.search([1.0, 0.0, 0.0], 3)
    assert [h.id for h in hits] == ["a", "c", "b"]
    assert [h.id for h in store.search([1.0, 0.0, 0.0], 3, {"doc_id": ["d2"]})] == ["b"]
    assert [h.id for h in store.search([1.0, 0.0, 0.0], 5, {"tags": ["x"]})] == ["a", "c"]


def test_index_persists_across_restart(settings, tmp_path):
    cfg = _settings(settings, tmp_path)
    first = LocalVectorStore(cfg)
    first.ensure(3, "m")
    first.upsert(_points())
    first.delete_doc("d2")
    second = LocalVectorStore(cfg)  # a fresh process would do exactly this
    assert second.count() == 2
    assert second.doc_ids() == {"d1"}
    assert [h.id for h in second.search([1.0, 0.0, 0.0], 2)] == ["a", "c"]
    assert second.dim == 3


def test_upsert_replaces_existing_point(settings, tmp_path):
    store = LocalVectorStore(_settings(settings, tmp_path))
    store.ensure(3, "m")
    store.upsert(_points())
    store.upsert([VectorPoint(id="a", vector=[0.0, 0.0, 1.0], payload={"doc_id": "d1", "embedding_model": "m"})])
    assert store.count() == 3
    assert store.search([0.0, 0.0, 1.0], 1)[0].id == "a"


def test_model_and_dimension_mismatch_require_reindex(settings, tmp_path):
    cfg = _settings(settings, tmp_path)
    store = LocalVectorStore(cfg)
    store.ensure(3, "m")
    store.upsert(_points())
    reopened = LocalVectorStore(cfg)
    with pytest.raises(EmbeddingMismatchError, match="reindex"):
        reopened.ensure(4, "m")
    with pytest.raises(EmbeddingMismatchError, match="other-model"):
        reopened.ensure(3, "other-model")
    reopened.reset()
    reopened.ensure(4, "other-model")  # allowed once reset
    assert LocalVectorStore(cfg).count() == 0


def test_numpy_fallback_matches_faiss(settings, tmp_path, monkeypatch):
    cfg = _settings(settings, tmp_path)
    store = LocalVectorStore(cfg)
    store.ensure(3, "m")
    store.upsert(_points())
    expected = [h.id for h in store.search([0.7, 0.3, 0.0], 3)]
    plain = LocalVectorStore(cfg)
    plain._faiss, plain._index, plain.backend = None, None, "numpy"
    assert [h.id for h in plain.search([0.7, 0.3, 0.0], 3)] == expected


def test_ingest_into_local_store_survives_restart(settings, tmp_path):
    cfg = _settings(settings, tmp_path)
    knowledge = tmp_path / "kb"
    knowledge.mkdir()
    write_doc(knowledge, "one.md", "# One\n\n" + "Hybrid retrieval combines BM25 and dense vectors. " * 8)
    embedder = build_embedder(cfg)
    with Ledger(tmp_path / "ledger.sqlite3") as ledger:
        result = ingest(knowledge, settings=cfg, store=build_store("faiss", cfg), ledger=ledger, embedder=embedder)
    assert not result.stats.errors
    reopened = build_store("faiss", cfg)
    assert reopened.count() > 0
    hits = reopened.search(embedder.embed(["hybrid retrieval BM25"])[0], 3)
    assert hits and hits[0].payload["doc_id"]
