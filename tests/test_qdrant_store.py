"""Qdrant adapter tests.

The unit tests need no server. The round-trip test runs only when ``QDRANT_URL`` is set
and ``qdrant-client`` is installed; it is skipped in the default suite.
"""

from __future__ import annotations

import os
import uuid

import pytest

from conftest import write_doc
from searchme_kb.config import Settings
from searchme_kb.embeddings import build_embedder
from searchme_kb.ledger import Ledger
from searchme_kb.pipeline import ingest
from searchme_kb.store import QdrantVectorStore, point_id


def test_point_id_is_a_stable_uuid():
    first = point_id("abc123")
    assert first == point_id("abc123")
    assert first != point_id("abc124")
    assert len(first) == 36 and first.count("-") == 4


def test_qdrant_store_requires_url():
    with pytest.raises(RuntimeError, match="QDRANT_URL"):
        QdrantVectorStore(Settings(qdrant_url=""))


def test_qdrant_store_reports_missing_client(monkeypatch):
    pytest.importorskip
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.startswith("qdrant_client"):
            raise ImportError("no qdrant_client")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(RuntimeError, match="qdrant-client"):
        QdrantVectorStore(Settings(qdrant_url="http://localhost:6333"))


def test_qdrant_round_trip(tmp_path):  # pragma: no cover - needs a live server
    if not os.environ.get("QDRANT_URL"):
        pytest.skip("integration test: set QDRANT_URL to run")
    pytest.importorskip("qdrant_client")

    settings = Settings.from_env()
    settings.collection = f"searchme_it_{uuid.uuid4().hex[:10]}"
    store = QdrantVectorStore(settings)
    root = tmp_path / "knowledge"
    root.mkdir()
    write_doc(root, "a.md", "# Retrieval\n\nAlpha hybrid retrieval content.\n", doc_id="doc.a")
    try:
        with Ledger(tmp_path / "ledger.sqlite3") as ledger:
            result = ingest(root, settings=settings, store=store, ledger=ledger, include_private=True)
        assert result.stats.added == 1
        vector = build_embedder(settings).embed(["alpha retrieval"])[0]
        hits = store.search(vector, 3, {"visibility": ["public"]})
        assert hits
        assert hits[0].payload["doc_id"] == "doc.a"
        assert hits[0].payload["text"]
        assert store.payloads()
    finally:
        store.reset()
