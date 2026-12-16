from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from conftest import write_doc


SPEC = importlib.util.spec_from_file_location(
    "deploy_check", Path(__file__).resolve().parents[1] / "scripts" / "deploy_check.py"
)
deploy_check = importlib.util.module_from_spec(SPEC)
sys.modules["deploy_check"] = deploy_check
SPEC.loader.exec_module(deploy_check)


def adapter(client: TestClient):
    def fetch(method, url, headers, body):
        path = "/" + url.split("://", 1)[1].split("/", 1)[1] if url.count("/") > 2 else "/"
        resp = client.request(method, path, headers=headers, content=body)
        return deploy_check.Response(resp.status_code, {k.lower(): v for k, v in resp.headers.items()}, resp.content)

    return fetch


def test_deploy_check_passes_against_hardened_app(settings, store, ledger, tmp_path):
    from test_api_protection import make_client

    root = tmp_path / "kb"
    root.mkdir()
    write_doc(root, "a.md", "# Retrieval\n\nRetrieval evaluation uses hybrid dense and BM25 scoring.\n", doc_id="p.a", title="A", doc_type="project")
    client = make_client(
        settings, store, ledger, root,
        cors_origins=("https://rusty0209.github.io",),
        enable_docs=False,
        rate_limit_enabled=False,
        ingest_token="x" * 30,
    )
    checker = deploy_check.Checker(adapter(client), sleep=lambda _s: None)
    checker.check_api("https://api.example.test", "https://rusty0209.github.io")
    failures = [r for r in checker.results if not r[1]]
    assert not failures, failures


def test_deploy_check_reports_unreachable_api():
    def down(method, url, headers, body):
        raise OSError("down")

    checker = deploy_check.Checker(down, sleep=lambda _s: None)
    checker.check_api("https://api.example.test", "https://rusty0209.github.io")
    assert checker.results[0][1] is False
    assert len(checker.results) == 1
