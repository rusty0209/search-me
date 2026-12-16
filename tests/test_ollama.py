"""Ollama provider and the ingest -> search -> ask -> agent workflow, against a stub server.

The stub speaks the small part of Ollama's HTTP API that the client uses (/api/chat and
/api/tags). No real model or Ollama install is needed.
"""

from __future__ import annotations

import dataclasses
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import write_doc
from searchme_kb.api import create_app
from searchme_kb.embeddings import build_embedder
from searchme_kb.pipeline import ingest
from searchme_kb.rag.llm import (
    LLMError,
    OllamaClient,
    OpenAICompatibleClient,
    UnavailableLLM,
    build_llm,
    canonical_provider,
)
from searchme_kb.rag.service import RAGService


class StubOllama:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.chat_reply = "Hybrid retrieval combines dense vectors with BM25 keyword scoring [1]."
        self.chat_status = 200
        self.raw_chat_body: str | None = None
        self.models = ["qwen2.5:7b"]
        self.delay = 0.0
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def _send(self, code, payload):
                body = payload if isinstance(payload, str) else json.dumps(payload)
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body.encode())

            def do_GET(self):
                stub.requests.append({"method": "GET", "path": self.path, "headers": dict(self.headers)})
                if self.path == "/api/tags":
                    self._send(200, {"models": [{"name": n} for n in stub.models]})
                else:
                    self._send(404, {"error": "not found"})

            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length) or b"{}")
                stub.requests.append({"method": "POST", "path": self.path, "body": body, "headers": dict(self.headers)})
                if stub.delay:
                    import time

                    time.sleep(stub.delay)
                if self.path != "/api/chat":
                    return self._send(404, {"error": "not found"})
                if stub.raw_chat_body is not None:
                    return self._send(stub.chat_status, stub.raw_chat_body)
                if stub.chat_status != 200:
                    return self._send(stub.chat_status, {"error": "model not found"})
                self._send(200, {
                    "model": body.get("model"),
                    "message": {"role": "assistant", "content": stub.chat_reply},
                    "done": True,
                    "done_reason": "stop",
                    "prompt_eval_count": 12,
                    "eval_count": 9,
                })

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def stub():
    server = StubOllama()
    yield server
    server.close()


def dead_url() -> str:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{sock.getsockname()[1]}"


def client_for(url: str, **kw) -> OllamaClient:
    return OllamaClient(base_url=url, model="qwen2.5:7b", timeout=kw.pop("timeout", 5), **kw)


# --- provider abstraction -------------------------------------------------------------


def test_provider_names_are_normalized():
    assert canonical_provider("OpenAI-Compatible") == "openai_compatible"
    assert canonical_provider("openai_compatible") == "openai_compatible"
    assert canonical_provider("ollama") == "ollama"
    assert canonical_provider("") == "none"


def test_build_llm_selects_provider_without_api_key(settings):
    ollama = build_llm(dataclasses.replace(settings, llm_provider="ollama", llm_api_key=""))
    assert isinstance(ollama, OllamaClient)
    assert ollama.base_url == "http://localhost:11434"
    assert ollama.model == "qwen2.5:7b"
    hosted = build_llm(dataclasses.replace(settings, llm_provider="openai_compatible"))
    assert isinstance(hosted, OpenAICompatibleClient)
    assert build_llm(dataclasses.replace(settings, llm_provider="openai-compatible")).provider == "openai_compatible"
    unknown = build_llm(dataclasses.replace(settings, llm_provider="mystery"))
    assert isinstance(unknown, UnavailableLLM)
    with pytest.raises(LLMError, match="unsupported LLM_PROVIDER"):
        unknown.complete(system="s", user="u")


def test_ollama_settings_come_from_environment(monkeypatch):
    from searchme_kb.config import Settings

    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.internal:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.2:3b")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    cfg = Settings.from_env()
    llm = build_llm(cfg)
    assert (llm.base_url, llm.model) == ("http://ollama.internal:11434", "llama3.2:3b")


# --- Ollama client --------------------------------------------------------------------


def test_chat_uses_api_chat_without_credentials(stub):
    response = client_for(stub.url, temperature=0.0, max_tokens=50).complete(system="sys", user="hello")
    assert response.text.startswith("Hybrid retrieval")
    assert response.provider == "ollama" and response.model == "qwen2.5:7b"
    assert response.usage["eval_count"] == 9
    request = stub.requests[-1]
    assert request["path"] == "/api/chat"
    assert request["body"]["stream"] is False
    assert request["body"]["messages"][0] == {"role": "system", "content": "sys"}
    assert request["body"]["options"] == {"temperature": 0.0, "num_predict": 50}
    assert "Authorization" not in request["headers"] and "authorization" not in request["headers"]


def test_unreachable_ollama_gives_actionable_error():
    with pytest.raises(LLMError, match="not reachable.*ollama serve.*ollama pull qwen2.5:7b"):
        client_for(dead_url(), timeout=2).complete(system="s", user="u")


def test_missing_model_gives_pull_hint(stub):
    stub.chat_status = 404
    with pytest.raises(LLMError, match="ollama pull qwen2.5:7b"):
        client_for(stub.url).complete(system="s", user="u")


def test_server_error_and_bad_payloads_are_graceful(stub):
    stub.chat_status = 500
    with pytest.raises(LLMError, match="HTTP 500"):
        client_for(stub.url).complete(system="s", user="u")
    stub.chat_status = 200
    stub.raw_chat_body = "not json"
    with pytest.raises(LLMError, match="not valid JSON"):
        client_for(stub.url).complete(system="s", user="u")
    stub.raw_chat_body = json.dumps({"error": "out of memory"})
    with pytest.raises(LLMError, match="out of memory"):
        client_for(stub.url).complete(system="s", user="u")
    stub.raw_chat_body = json.dumps({"message": {"content": "  "}})
    with pytest.raises(LLMError, match="empty"):
        client_for(stub.url).complete(system="s", user="u")


def test_timeout_is_configurable_and_reported(stub):
    stub.delay = 1.5
    with pytest.raises(LLMError, match="did not answer within 0.3s"):
        client_for(stub.url, timeout=0.3).complete(system="s", user="u")


def test_status_reports_reachability_and_model_availability(stub):
    ok = client_for(stub.url).status()
    assert ok["reachable"] is True and ok["model_available"] is True
    stub.models = ["other:1b"]
    missing = client_for(stub.url).status()
    assert missing["reachable"] is True and missing["model_available"] is False
    assert "ollama pull" in missing["detail"]
    down = client_for(dead_url()).status()
    assert down["reachable"] is False


def test_hosted_client_redacts_key_from_errors():
    client = OpenAICompatibleClient(base_url=dead_url() + "/v1", model="m", api_key="sk-secret-value", timeout=1)
    with pytest.raises(LLMError) as err:
        client.complete(system="s", user="u")
    assert "sk-secret-value" not in str(err.value)
    assert "api_key" not in client.status()  # only a boolean flag, never the key
    assert "sk-secret-value" not in json.dumps(client.status())


# --- API workflow ---------------------------------------------------------------------

BODY = "# Retrieval\n\nHybrid retrieval combines dense vectors and BM25 keyword scoring for search.\n"


@pytest.fixture
def knowledge(tmp_path: Path) -> Path:
    root = tmp_path / "knowledge"
    root.mkdir()
    write_doc(root, "alpha.md", BODY, doc_id="project.alpha", title="Alpha", doc_type="project")
    return root


def api(settings, store, ledger, knowledge, url) -> TestClient:
    ingest(knowledge, settings=settings, store=store, ledger=ledger, include_private=False)
    cfg = dataclasses.replace(
        settings, llm_provider="ollama", ollama_base_url=url, ollama_model="qwen2.5:7b",
        llm_api_key="", llm_timeout_seconds=5.0, rate_limit_enabled=False,
        context_max_chunks=4, min_term_coverage=0.0,
    )
    service = RAGService(cfg, store, build_embedder(cfg), knowledge_dir=str(knowledge))
    return TestClient(create_app(settings=cfg, service=service), raise_server_exceptions=False)


def test_full_workflow_with_ollama(settings, store, ledger, knowledge, stub):
    client = api(settings, store, ledger, knowledge, stub.url)

    # ingest happened in api(); search must work and must not call the LLM
    chat_calls_before = sum(1 for r in stub.requests if r["method"] == "POST")
    search = client.post("/api/search", json={"query": "hybrid retrieval BM25"})
    assert search.status_code == 200
    assert search.json()["results"]
    assert sum(1 for r in stub.requests if r["method"] == "POST") == chat_calls_before

    status = client.get("/api/llm/status").json()
    assert status["provider"] == "ollama" and status["reachable"] is True
    assert status["model_available"] is True and status["search_available"] is True

    # ask: make the stub cite whatever chunk the retriever returns
    retrieved = client.post("/api/search", json={"query": "hybrid retrieval BM25"}).json()
    chunk_id = retrieved["results"][0]["chunk_id"]
    stub.chat_reply = f"Hybrid retrieval combines dense vectors and BM25 keyword scoring. [chunk:{chunk_id}]"
    ask = client.post("/api/ask", json={"query": "How does hybrid retrieval work?"})
    assert ask.status_code == 200, ask.text
    body = ask.json()
    assert body["model"]["answer_provider"] == "ollama"
    assert body["status"] in {"answered", "withheld_unverified", "insufficient_evidence"}
    if body["status"] == "answered":
        assert body["citations"]

    # agent: deterministic investigation plus optional model summary
    stub.chat_reply = "Hybrid retrieval is documented in the selected passage [1]."
    agent = client.post("/api/agent/investigate", json={"query": "What retrieval work is documented?", "synthesize": True})
    assert agent.status_code == 200, agent.text
    result = agent.json()
    assert result["model_synthesis"]["status"] == "ok"
    assert result["model_synthesis"]["provider"] == "ollama"
    assert result["model_synthesis"]["cited_chunk_ids"]
    plain = client.post("/api/agent/investigate", json={"query": "What retrieval work is documented?"}).json()
    assert "model_synthesis" not in plain and plain["model"]["llm_used"] is False


def test_agent_withholds_summary_with_invalid_citations(settings, store, ledger, knowledge, stub):
    client = api(settings, store, ledger, knowledge, stub.url)
    stub.chat_reply = "An invented claim with a bad citation [99]."
    result = client.post("/api/agent/investigate", json={"query": "What retrieval work is documented?", "synthesize": True}).json()
    assert result["model_synthesis"]["status"] == "withheld_unverified"
    assert "text" not in result["model_synthesis"]


def test_search_survives_ollama_outage_and_errors_are_explicit(settings, store, ledger, knowledge):
    client = api(settings, store, ledger, knowledge, dead_url())

    search = client.post("/api/search", json={"query": "hybrid retrieval BM25"})
    assert search.status_code == 200

    status = client.get("/api/llm/status")
    assert status.status_code == 200
    assert status.json()["reachable"] is False and status.json()["search_available"] is True

    ask = client.post("/api/ask", json={"query": "How does hybrid retrieval work?"})
    assert ask.status_code == 503
    assert "Ollama is not reachable" in ask.json()["error"]["message"]

    agent = client.post("/api/agent/investigate", json={"query": "What retrieval work is documented?", "synthesize": True})
    assert agent.status_code == 200  # the deterministic investigation is still returned
    synth = agent.json()["model_synthesis"]
    assert synth["status"] == "unavailable" and "Ollama" in synth["error"]
    assert "text" not in synth
    assert agent.json()["model"]["llm_used"] is False


def test_status_never_exposes_secrets(settings, store, ledger, knowledge):
    ingest(knowledge, settings=settings, store=store, ledger=ledger, include_private=False)
    cfg = dataclasses.replace(
        settings, llm_provider="openai_compatible", llm_base_url=dead_url() + "/v1",
        llm_api_key="sk-very-secret-key", llm_timeout_seconds=1.0, rate_limit_enabled=False,
    )
    service = RAGService(cfg, store, build_embedder(cfg), knowledge_dir=str(knowledge))
    client = TestClient(create_app(settings=cfg, service=service))
    for path in ("/api/llm/status", "/health"):
        text = client.get(path).text
        assert "sk-very-secret-key" not in text
        assert "api_key" not in text
