#!/usr/bin/env python3
"""Verify the published static Search Me site, and optionally a local or self-hosted backend.

Usage:
    python scripts/deploy_check.py --frontend https://rusty0209.github.io/search-me/
    python scripts/deploy_check.py --api http://localhost:8000     # local backend smoke check

The public site is fully static and needs no backend. Exit status is non-zero if any check
fails. Nothing here needs a secret.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable

EVIL_ORIGIN = "https://evil.example"


@dataclass
class Response:
    status: int
    headers: dict[str, str]
    body: bytes

    def json(self):
        return json.loads(self.body.decode("utf-8"))


Fetch = Callable[[str, str, dict[str, str], bytes | None], Response]


def urllib_fetch(method: str, url: str, headers: dict[str, str], body: bytes | None) -> Response:
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:  # noqa: S310 (https/http only)
            return Response(resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read())
    except urllib.error.HTTPError as exc:
        return Response(exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read())


def _origin(url: str) -> str:
    scheme, rest = url.split("://", 1)
    return f"{scheme}://{rest.split('/', 1)[0]}"


class Checker:
    def __init__(self, fetch: Fetch, sleep: Callable[[float], None] = time.sleep):
        self.fetch = fetch
        self.sleep = sleep
        self.results: list[tuple[str, bool, str]] = []

    def record(self, name: str, ok: bool, detail: str = "") -> bool:
        self.results.append((name, ok, detail))
        return ok

    def wait_until_up(self, url: str, attempts: int = 12, delay: float = 10.0) -> bool:
        for attempt in range(attempts):
            try:
                if self.fetch("GET", url, {}, None).status == 200:
                    return True
            except Exception:
                pass
            if attempt < attempts - 1:
                self.sleep(delay)
        return False

    def check_api(self, api: str, origin: str, require_hidden_docs: bool = True) -> None:
        api = api.rstrip("/")
        up = self.wait_until_up(f"{api}/healthz")
        self.record("liveness /healthz", up, "reachable" if up else "not reachable after retries")
        if not up:
            return

        ready = self.fetch("GET", f"{api}/health", {}, None)
        chunks = None
        embedding: dict = {}
        if ready.status == 200:
            try:
                body = ready.json()
                chunks = body.get("store", {}).get("chunks")
                embedding = body.get("embedding") or {}
            except Exception:
                pass
        self.record(
            "readiness /health (store populated)",
            ready.status == 200 and bool(chunks),
            f"status={ready.status} chunks={chunks}",
        )

        if embedding:
            self.record(
                "embedding index compatible (no reindex required)",
                embedding.get("reindex_required") is False and embedding.get("available") is not False,
                f"model={embedding.get('model')} dim={embedding.get('dimensions')} "
                f"semantic={embedding.get('semantic')}",
            )

        pre = self.fetch(
            "OPTIONS",
            f"{api}/api/search",
            {
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
            None,
        )
        allowed = pre.headers.get("access-control-allow-origin")
        self.record("CORS preflight allows frontend origin", pre.status == 200 and allowed == origin, f"status={pre.status} allow-origin={allowed}")

        bad = self.fetch(
            "OPTIONS",
            f"{api}/api/search",
            {"Origin": EVIL_ORIGIN, "Access-Control-Request-Method": "POST"},
            None,
        )
        leaked = bad.headers.get("access-control-allow-origin")
        self.record("CORS preflight rejects other origins", leaked not in (EVIL_ORIGIN, "*"), f"allow-origin={leaked}")

        body = json.dumps({"query": "retrieval evaluation", "top_k": 3}).encode()
        search = self.fetch(
            "POST", f"{api}/api/search", {"Content-Type": "application/json", "Origin": origin}, body
        )
        hits = None
        try:
            payload = search.json()
            hits = len(payload.get("results", payload.get("hits", [])))
        except Exception:
            pass
        self.record(
            "POST /api/search from frontend origin",
            search.status == 200 and search.headers.get("access-control-allow-origin") == origin and bool(hits),
            f"status={search.status} results={hits} acao={search.headers.get('access-control-allow-origin')}",
        )

        invalid = self.fetch(
            "POST", f"{api}/api/search", {"Content-Type": "application/json"}, b'{"query": ""}'
        )
        envelope_ok = False
        try:
            error = invalid.json().get("error", {})
            envelope_ok = error.get("code") is not None and bool(error.get("request_id"))
        except Exception:
            pass
        self.record("invalid body returns 422 envelope", invalid.status == 422 and envelope_ok, f"status={invalid.status}")

        if require_hidden_docs:
            docs = self.fetch("GET", f"{api}/docs", {}, None)
            self.record("OpenAPI docs hidden", docs.status == 404, f"status={docs.status}")

        metrics = self.fetch("GET", f"{api}/api/metrics", {}, None)
        self.record("metrics not public", metrics.status in (401, 403, 404), f"status={metrics.status}")

        ingest = self.fetch("POST", f"{api}/api/ingest", {"Content-Type": "application/json"}, b"{}")
        self.record("ingest requires token", ingest.status in (401, 403), f"status={ingest.status}")

        req_id = self.fetch("GET", f"{api}/healthz", {}, None).headers.get("x-request-id")
        self.record("request id header present", bool(req_id), "present" if req_id else "missing")

    def check_frontend(self, frontend: str, api: str | None) -> None:
        base = frontend if frontend.endswith("/") else frontend + "/"
        for path in ("", "projects/", "search.html", "sitemap.xml", "robots.txt"):
            resp = self.fetch("GET", base + path, {}, None)
            self.record(f"frontend {path or 'index'} reachable", resp.status == 200, f"status={resp.status}")
        cfg = self.fetch("GET", base + "assets/config.js", {}, None)
        text = cfg.body.decode("utf-8", "replace")
        if api:
            self.record(
                "frontend config.js points at API",
                cfg.status == 200 and f'apiBaseUrl: "{api.rstrip("/")}"' in text,
                f"status={cfg.status}",
            )
        else:
            self.record(
                "frontend is static (config.js has no API URL)",
                cfg.status == 200 and 'apiBaseUrl: ""' in text,
                f"status={cfg.status}",
            )
            data = self.fetch("GET", base + "assets/data.js", {}, None)
            self.record("frontend knowledge export (data.js) reachable", data.status == 200 and len(data.body) > 1000, f"status={data.status}")


def main(argv: list[str] | None = None, fetch: Fetch = urllib_fetch) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", help="Backend base URL to smoke-test, for example http://localhost:8000")
    parser.add_argument("--frontend", help="Frontend URL, for example https://rusty0209.github.io/search-me/")
    parser.add_argument("--allow-docs", action="store_true", help="Do not require /docs to be hidden")
    args = parser.parse_args(argv)
    if not args.api and not args.frontend:
        parser.error("provide --api, --frontend, or both")
    checker = Checker(fetch)
    if args.api:
        origin = _origin(args.frontend) if args.frontend else "https://rusty0209.github.io"
        checker.check_api(args.api, origin, require_hidden_docs=not args.allow_docs)
    if args.frontend:
        checker.check_frontend(args.frontend, args.api)
    failed = 0
    for name, ok, detail in checker.results:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" ({detail})" if detail else ""))
        failed += 0 if ok else 1
    print(f"{len(checker.results) - failed}/{len(checker.results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
