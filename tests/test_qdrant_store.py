"""Qdrant adapter tests that need no server and no client install."""

from __future__ import annotations

import pytest

from searchme_kb.config import Settings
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


@pytest.mark.skip(reason="integration test: needs a live Qdrant and qdrant-client installed")
def test_qdrant_round_trip():  # pragma: no cover
    ...
