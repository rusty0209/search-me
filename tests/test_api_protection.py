"""Public-API protections: validation, errors, CORS, limits, observability, production config."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import write_doc
from searchme_kb.api import create_app
from searchme_kb.api.protection import SlidingWindowLimiter, client_ip, route_label
from searchme_kb.embeddings import build_embedder
from searchme_kb.pipeline import ingest
from searchme_kb.rag.service import RAGService

ORIGIN = "https://rusty0209.github.io"
BODY = "# Retrieval\n\nHybrid retrieval combines dense vectors and BM25 keyword scoring.\n"
TOKEN = "t" * 32


@pytest.fixture
def knowledge(tmp_path: Path) -> Path:
    root = tmp_path / "knowledge"
    root.mkdir()
    write_doc(root, "alpha.md", BODY, doc_id="project.alpha", title="Alpha", doc_type="project")
    private = write_doc(
        root, "private.md", "# P\n\nprivateomega secret.\n", doc_id="project.private", title="P"
    )
    private.write_text(private.read_text().replace("visibility: public", "visibility: private"))
    return root


def make_client(settings, store, ledger, knowledge: Path, **overrides) -> TestClient:
    ingest(knowledge, settings=settings, store=store, ledger=ledger, include_private=True)
    settings = dataclasses.replace(settings, **overrides)
    service = RAGService(
        settings, store, build_embedder(settings), knowledge_dir=str(knowledge)
    )
    return TestClient(create_app(settings=settings, service=service), raise_server_exceptions=False)


def test_request_id_is_generated_kept_when_safe_and_replaced_when_unsafe(
    settings, store, ledger, knowledge
):
    client = make_client(settings, store, ledger, knowledge)

    generated = client.get("/healthz").headers["x-request-id"]
    assert len(generated) == 32

    kept = client.get("/healthz", headers={"X-Request-ID": "client-id-12345"})
    assert kept.headers["x-request-id"] == "client-id-12345"

    replaced = client.get("/healthz", headers={"X-Request-ID": "bad id with spaces\t"})
    assert replaced.headers["x-request-id"] != "bad id with spaces\t"


def test_security_headers_are_present(settings, store, ledger, knowledge):
    response = make_client(settings, store, ledger, knowledge).get("/healthz")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_validation_error_has_envelope_and_does_not_echo_input(
    settings, store, ledger, knowledge
):
    client = make_client(settings, store, ledger, knowledge)
    response = client.post("/api/search", json={"query": "   ", "top_k": 999, "extra": "SECRETVALUE"})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["request_id"] == response.headers["x-request-id"]
    assert body["error"]["fields"]
    assert "SECRETVALUE" not in response.text


@pytest.mark.parametrize("query", ["", "   ", "bad\x00query", "x" * 2001])
def test_bad_queries_are_rejected(settings, store, ledger, knowledge, query):
    client = make_client(settings, store, ledger, knowledge)
    assert client.post("/api/search", json={"query": query}).status_code == 422


def test_filter_lists_are_bounded(settings, store, ledger, knowledge):
    client = make_client(settings, store, ledger, knowledge)
    too_many = {"doc_types": ["project"] * 21}
    assert client.post("/api/search", json={"query": "retrieval", "filters": too_many}).status_code == 422


def test_unknown_route_and_method_use_error_envelope(settings, store, ledger, knowledge):
    client = make_client(settings, store, ledger, knowledge)
    missing = client.get("/nope")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"
    wrong = client.get("/api/search")
    assert wrong.status_code == 405 and wrong.json()["error"]["code"] == "method_not_allowed"


def test_project_id_is_validated(settings, store, ledger, knowledge):
    client = make_client(settings, store, ledger, knowledge)
    assert client.get("/api/projects/project.alpha").status_code == 200
    assert client.get("/api/projects/..%2F..%2Fetc").status_code in {400, 404}
    assert client.get("/api/projects/" + "a" * 300).status_code == 400


def test_oversized_declared_body_is_rejected_before_parsing(settings, store, ledger, knowledge):
    client = make_client(settings, store, ledger, knowledge, max_request_bytes=200)
    response = client.post("/api/search", json={"query": "a" * 500})
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_oversized_streamed_body_is_rejected(settings, store, ledger, knowledge):
    client = make_client(settings, store, ledger, knowledge, max_request_bytes=200)

    def chunks():
        for _ in range(10):
            yield b'{"query": "' + b"a" * 100 + b'"}'

    response = client.post("/api/search", content=chunks(), headers={"Content-Type": "application/json"})
    assert response.status_code == 413


def test_expensive_endpoints_have_a_stricter_limit_and_health_is_exempt(
    settings, store, ledger, knowledge
):
    client = make_client(
        settings, store, ledger, knowledge,
        rate_limit_per_minute=100, rate_limit_expensive_per_minute=3,
    )
    statuses = [client.post("/api/search", json={"query": "retrieval"}).status_code for _ in range(5)]
    assert statuses == [200, 200, 200, 429, 429]

    limited = client.post("/api/search", json={"query": "retrieval"})
    assert int(limited.headers["retry-after"]) >= 1
    assert limited.json()["error"]["code"] == "rate_limited"
    # Cheap reads use the general bucket, and liveness is never limited.
    assert client.get("/api/projects").status_code == 200
    assert all(client.get("/healthz").status_code == 200 for _ in range(10))


def test_rate_limit_can_be_disabled(settings, store, ledger, knowledge):
    client = make_client(
        settings, store, ledger, knowledge,
        rate_limit_enabled=False, rate_limit_expensive_per_minute=1,
    )
    assert all(client.post("/api/search", json={"query": "retrieval"}).status_code == 200 for _ in range(4))


def test_cors_allows_only_configured_origin_and_exposes_request_id(
    settings, store, ledger, knowledge
):
    client = make_client(settings, store, ledger, knowledge, cors_origins=(ORIGIN,))

    allowed = client.options(
        "/api/ask",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == ORIGIN

    denied = client.options(
        "/api/ask",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in denied.headers

    simple = client.get("/health", headers={"Origin": ORIGIN})
    assert simple.headers["access-control-allow-origin"] == ORIGIN
    assert "x-request-id" in simple.headers["access-control-expose-headers"].lower()


def test_cors_headers_are_present_on_rate_limited_responses(settings, store, ledger, knowledge):
    client = make_client(
        settings, store, ledger, knowledge,
        cors_origins=(ORIGIN,), rate_limit_expensive_per_minute=1,
    )
    headers = {"Origin": ORIGIN}
    client.post("/api/search", json={"query": "retrieval"}, headers=headers)
    limited = client.post("/api/search", json={"query": "retrieval"}, headers=headers)
    assert limited.status_code == 429
    assert limited.headers["access-control-allow-origin"] == ORIGIN


def test_unhandled_exception_returns_generic_500_with_cors_and_no_leak(
    settings, store, ledger, knowledge, monkeypatch
):
    client = make_client(settings, store, ledger, knowledge, cors_origins=(ORIGIN,))

    def boom(*_args, **_kwargs):
        raise KeyError("db-password-in-message")

    monkeypatch.setattr(client.app.state.service, "sources", boom)
    response = client.get("/api/sources", headers={"Origin": ORIGIN})

    assert response.status_code == 500
    assert "db-password-in-message" not in response.text
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert response.headers["x-request-id"]


def test_ingest_requires_token_blocks_private_and_tolerates_odd_tokens(
    settings, store, ledger, knowledge
):
    client = make_client(settings, store, ledger, knowledge, ingest_token=TOKEN)

    assert client.post("/api/ingest", json={}).status_code == 401
    assert client.post("/api/ingest", json={}, headers={"X-Ingest-Token": "wrong"}).status_code == 401
    # A non-ASCII token must be a 401, never a 500 from compare_digest.
    assert client.post("/api/ingest", json={}, headers={"X-Ingest-Token": "é".encode("utf-8")}).status_code == 401

    private = client.post(
        "/api/ingest", json={"include_private": True}, headers={"X-Ingest-Token": TOKEN}
    )
    assert private.status_code == 400
    ok = client.post("/api/ingest", json={"dry_run": True}, headers={"X-Ingest-Token": TOKEN})
    assert ok.status_code == 200


def test_metrics_are_disabled_without_a_token_and_protected_with_one(
    settings, store, ledger, knowledge
):
    disabled = make_client(settings, store, ledger, knowledge)
    assert disabled.get("/api/metrics").status_code == 404

    client = make_client(settings, store, ledger, knowledge, metrics_token=TOKEN)
    assert client.get("/api/metrics").status_code == 404
    assert client.get("/api/metrics", headers={"Authorization": "Bearer wrong"}).status_code == 404

    client.post("/api/search", json={"query": "retrieval"})
    snapshot = client.get("/api/metrics", headers={"Authorization": f"Bearer {TOKEN}"}).json()
    assert snapshot["requests_by_route"]["POST /api/search"] == 1
    assert "2xx" in snapshot["responses_by_class"]
    assert snapshot["latency_ms"]["count"] >= 1


def test_metrics_route_labels_have_bounded_cardinality(settings, store, ledger, knowledge):
    assert route_label("/api/projects/anything-goes") == "/api/projects/{project_id}"
    assert route_label("/wp-admin/setup.php") == "other"
    client = make_client(settings, store, ledger, knowledge, metrics_token=TOKEN)
    for index in range(20):
        client.get(f"/scan-{index}")
    snapshot = client.get("/api/metrics", headers={"Authorization": f"Bearer {TOKEN}"}).json()
    assert len(snapshot["requests_by_route"]) <= 3


def test_access_logs_exclude_query_text(settings, store, ledger, knowledge, caplog):
    client = make_client(settings, store, ledger, knowledge)
    with caplog.at_level("INFO", logger="searchme"):
        caplog.handler.setLevel("INFO")
        import logging

        logging.getLogger("searchme").addHandler(caplog.handler)
        try:
            client.post("/api/search", json={"query": "my-private-search-phrase"})
        finally:
            logging.getLogger("searchme").removeHandler(caplog.handler)
    joined = "\n".join(record.getMessage() for record in caplog.records)
    assert "request" in joined
    assert "my-private-search-phrase" not in joined


def test_sliding_window_limiter_allows_after_window_and_bounds_memory():
    limiter = SlidingWindowLimiter(window_seconds=10, max_keys=3)
    assert limiter.check("a", 2, now=0) == (True, 0)
    assert limiter.check("a", 2, now=1) == (True, 0)
    allowed, retry = limiter.check("a", 2, now=2)
    assert not allowed and retry == 8
    assert limiter.check("a", 2, now=11)[0]
    for index in range(10):
        limiter.check(f"key-{index}", 1, now=20 + index)
    assert len(limiter._hits) <= 3
    assert limiter.check("anyone", 0)[0]


def test_client_ip_trusts_forwarded_header_only_when_configured():
    scope = {"headers": [(b"x-forwarded-for", b"6.6.6.6, 203.0.113.7")], "client": ("10.0.0.1", 1)}
    assert client_ip(scope, trust_proxy=False) == "10.0.0.1"
    assert client_ip(scope, trust_proxy=True) == "203.0.113.7"
    assert client_ip({"headers": [], "client": None}, trust_proxy=True) == "unknown"


def _production_settings(settings, **overrides):
    values = dict(
        environment="production",
        cors_origins=(ORIGIN,),
        qdrant_url="https://example.cloud.qdrant.io",
        ingest_token=TOKEN,
        allow_hashing_embeddings=True,
    )
    values.update(overrides)
    return dataclasses.replace(settings, **values)


def test_production_requires_safe_configuration(settings):
    assert _production_settings(settings).production_problems() == []
    bad = dataclasses.replace(settings, environment="production")
    problems = " ".join(bad.production_problems())
    for name in ("CORS_ORIGINS", "QDRANT_URL", "INGEST_TOKEN"):
        assert name in problems

    cases = {
        "*": "must not contain",
        "http://example.com": "https://",
        "https://rusty0209.github.io/search-me/": "bare origins",
    }
    for origin, expected in cases.items():
        problems = _production_settings(settings, cors_origins=(origin,)).production_problems()
        assert any(expected in item for item in problems), (origin, problems)
    assert _production_settings(settings, allow_private=True).production_problems()
    assert _production_settings(settings, ingest_token="short").production_problems()


def test_production_refuses_hashing_unless_acknowledged(settings):
    cfg = _production_settings(settings, allow_hashing_embeddings=False)
    assert any("EMBEDDING_PROVIDER=hashing" in p for p in cfg.production_problems())
    semantic = _production_settings(
        settings, allow_hashing_embeddings=False, embedding_provider="sentence-transformers"
    )
    assert semantic.production_problems() == []


def test_production_app_refuses_to_start_when_unsafe(settings, store):
    unsafe = dataclasses.replace(settings, environment="production")
    with pytest.raises(RuntimeError, match="unsafe production configuration"):
        create_app(settings=unsafe, store=store)


def test_production_hides_docs_and_infrastructure_errors(settings, store, ledger, knowledge):
    ingest(knowledge, settings=settings, store=store, ledger=ledger, include_private=True)
    prod = _production_settings(settings)
    service = RAGService(prod, store, build_embedder(prod), knowledge_dir=str(knowledge))
    client = TestClient(create_app(settings=prod, service=service), raise_server_exceptions=False)

    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404

    health = client.get("/health").json()
    assert health["status"] == "ok"
    assert "llm" not in health and "retrieval" not in health

    def broken():
        raise RuntimeError("connect to https://secret-cluster.qdrant.io failed")

    store.count = broken  # type: ignore[method-assign]
    degraded = client.get("/health")
    assert degraded.status_code == 503
    assert "secret-cluster" not in degraded.text


def test_health_reports_empty_store_as_not_ready(settings, store, knowledge):
    service = RAGService(settings, store, build_embedder(settings), knowledge_dir=str(knowledge))
    client = TestClient(create_app(settings=settings, service=service))
    assert client.get("/healthz").status_code == 200
    assert client.get("/health").status_code == 503


def test_startup_ingest_populates_an_empty_store(settings, store, knowledge, tmp_path):
    cfg = dataclasses.replace(
        settings, auto_ingest_on_startup=True, ledger_path=tmp_path / "startup.sqlite3"
    )
    service = RAGService(cfg, store, build_embedder(cfg), knowledge_dir=str(knowledge))
    with TestClient(create_app(settings=cfg, service=service)) as client:
        client.app.state.sync_thread.join(timeout=30)
        assert client.get("/health").status_code == 200
    assert store.count() > 0
    assert "project.private" not in store.doc_ids()


def test_startup_ingest_failure_does_not_crash_the_app(settings, store, knowledge, monkeypatch):
    cfg = dataclasses.replace(settings, auto_ingest_on_startup=True)
    service = RAGService(cfg, store, build_embedder(cfg), knowledge_dir=str(knowledge))

    def fail(**_kwargs):
        raise RuntimeError("qdrant unreachable")

    monkeypatch.setattr(service, "ingest", fail)
    with TestClient(create_app(settings=cfg, service=service)) as client:
        client.app.state.sync_thread.join(timeout=30)
        assert client.get("/healthz").status_code == 200
        assert client.get("/health").status_code == 503
