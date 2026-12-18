"""Public API protections as one ASGI middleware.

Responsibilities, in order:

1. assign a request ID (a safe client-provided value is kept, otherwise generated);
2. reject oversized bodies before they are parsed;
3. apply a per-client sliding-window rate limit with a stricter bucket for the
   endpoints that do real retrieval or LLM work;
4. convert unhandled exceptions to a generic JSON 500 so internals never leak;
5. add security headers and write one structured access-log line.

Rate limiting is in process. That is correct for one web instance. If the service is ever
scaled to several instances, each keeps its own window, so the effective limit becomes
``limit * instances``; move the counters to a shared store before relying on a hard cap.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import uuid
from collections import deque
from typing import Any

from .observability import LOGGER_NAME, Metrics, log_event

_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
EXPENSIVE_PATHS = frozenset({"/api/search", "/api/ask", "/api/agent/investigate"})
RATE_EXEMPT_PATHS = frozenset({"/healthz"})
SECURITY_HEADERS = (
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
    (b"cross-origin-resource-policy", b"cross-origin"),
    (b"permissions-policy", b"geolocation=(), microphone=(), camera=()"),
    (b"cache-control", b"no-store"),
)


class SlidingWindowLimiter:
    """Per-key sliding window. Memory is bounded by ``max_keys`` with oldest-first eviction."""

    def __init__(self, *, window_seconds: float = 60.0, max_keys: int = 10_000) -> None:
        self.window = window_seconds
        self.max_keys = max_keys
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, *, now: float | None = None) -> tuple[bool, int]:
        """Return ``(allowed, retry_after_seconds)`` and record the hit when allowed."""
        if limit <= 0:
            return True, 0
        moment = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits.get(key)
            if hits is None:
                if len(self._hits) >= self.max_keys:
                    self._evict(moment)
                hits = self._hits[key] = deque()
            cutoff = moment - self.window
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= limit:
                retry = int(max(1.0, hits[0] + self.window - moment) + 0.999)
                return False, retry
            hits.append(moment)
            return True, 0

    def _evict(self, moment: float) -> None:
        cutoff = moment - self.window
        for key in [k for k, v in self._hits.items() if not v or v[-1] <= cutoff]:
            del self._hits[key]
        while len(self._hits) >= self.max_keys:
            del self._hits[next(iter(self._hits))]


class BodyTooLarge(Exception):
    """Raised from the receive channel when a streamed body exceeds the limit."""


KNOWN_ROUTES = frozenset(
    {
        "/health", "/healthz", "/agent", "/api/search", "/api/ask", "/api/agent/investigate",
        "/api/ingest", "/api/sources", "/api/projects", "/api/metrics", "/docs", "/openapi.json",
    }
)


def route_label(path: str) -> str:
    """Bounded-cardinality route label so scanners cannot grow the metrics table."""
    if path in KNOWN_ROUTES:
        return path
    if path.startswith("/api/projects/"):
        return "/api/projects/{project_id}"
    return "other"


def _header(scope: dict[str, Any], name: bytes) -> str:
    for key, value in scope.get("headers", []):
        if key == name:
            return value.decode("latin-1")
    return ""


def client_ip(scope: dict[str, Any], *, trust_proxy: bool) -> str:
    """Client address. Forwarded headers are honoured only when explicitly trusted.

    A reverse proxy terminates TLS and appends the real client to ``X-Forwarded-For``. Trusting the
    header when the app is directly reachable would let any caller pick their own rate-limit
    key, so the default is to use the socket peer.
    """
    if trust_proxy:
        forwarded = _header(scope, b"x-forwarded-for")
        if forwarded:
            # The right-most entry is the one appended by the platform's own proxy.
            candidate = forwarded.split(",")[-1].strip()
            if candidate:
                return candidate[:64]
    client = scope.get("client")
    return str(client[0]) if client else "unknown"


def error_body(code: str, message: str, request_id: str, **extra: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "detail": message,
        "error": {"code": code, "message": message, "request_id": request_id},
    }
    if extra:
        body["error"].update(extra)
    return body


class RequestGuardMiddleware:
    def __init__(
        self,
        app: Any,
        *,
        metrics: Metrics,
        rate_limit_enabled: bool,
        rate_limit_per_minute: int,
        rate_limit_expensive_per_minute: int,
        max_request_bytes: int,
        trust_proxy_headers: bool,
        limiter: SlidingWindowLimiter | None = None,
    ) -> None:
        self.app = app
        self.metrics = metrics
        self.enabled = rate_limit_enabled
        self.limit = rate_limit_per_minute
        self.expensive_limit = rate_limit_expensive_per_minute
        self.max_bytes = max_request_bytes
        self.trust_proxy = trust_proxy_headers
        self.limiter = limiter or SlidingWindowLimiter()
        self.logger = logging.getLogger(LOGGER_NAME)

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = time.perf_counter()
        incoming = _header(scope, b"x-request-id")
        request_id = incoming if _REQUEST_ID.match(incoming) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        path = scope["path"]
        method = scope["method"]
        ip = client_ip(scope, trust_proxy=self.trust_proxy)
        state = {"status": 500, "started": False, "oversized": False, "suppress": False}

        async def emit(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                state["status"] = message["status"]
                state["started"] = True
                headers = list(message.get("headers", []))
                present = {key.lower() for key, _ in headers}
                headers.append((b"x-request-id", request_id.encode()))
                for key, value in SECURITY_HEADERS:
                    if key not in present:
                        headers.append((key, value))
                message = {**message, "headers": headers}
            await send(message)

        async def respond(status: int, body: dict[str, Any], extra: list | None = None) -> None:
            payload = json.dumps(body).encode()
            headers = [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(payload)).encode()),
                *(extra or []),
            ]
            await emit({"type": "http.response.start", "status": status, "headers": headers})
            await emit({"type": "http.response.body", "body": payload})

        async def send_wrapper(message: dict[str, Any]) -> None:
            if state["suppress"]:
                return
            if (
                state["oversized"]
                and message["type"] == "http.response.start"
                and not state["started"]
            ):
                # FastAPI converts a failed body read into its own 400. Replace whatever the
                # app tried to send with a 413 and drop the rest of its response.
                state["suppress"] = True
                self.metrics.count("rejected_too_large")
                await respond(
                    413,
                    error_body("payload_too_large", "Request body is too large.", request_id),
                )
                return
            await emit(message)

        try:
            if method != "OPTIONS" and path not in RATE_EXEMPT_PATHS and self.enabled:
                expensive = method == "POST" and path in EXPENSIVE_PATHS
                limit = self.expensive_limit if expensive else self.limit
                bucket = f"{'x' if expensive else 'g'}:{ip}"
                allowed, retry_after = self.limiter.check(bucket, limit)
                if not allowed:
                    self.metrics.count("rate_limited")
                    log_event(
                        self.logger, logging.WARNING, "rate_limited",
                        request_id=request_id, path=path, retry_after=retry_after,
                    )
                    await respond(
                        429,
                        error_body(
                            "rate_limited",
                            "Too many requests. Please retry later.",
                            request_id,
                            retry_after_seconds=retry_after,
                        ),
                        [(b"retry-after", str(retry_after).encode())],
                    )
                    return

            declared = _header(scope, b"content-length")
            if declared.isdigit() and int(declared) > self.max_bytes:
                self.metrics.count("rejected_too_large")
                await respond(
                    413,
                    error_body("payload_too_large", "Request body is too large.", request_id),
                )
                return

            received = 0

            async def limited_receive() -> dict[str, Any]:
                nonlocal received
                message = await receive()
                if message["type"] == "http.request":
                    received += len(message.get("body", b""))
                    if received > self.max_bytes:
                        state["oversized"] = True
                        raise BodyTooLarge
                return message

            await self.app(scope, limited_receive, send_wrapper)
        except BodyTooLarge:
            if not state["started"]:
                self.metrics.count("rejected_too_large")
                await respond(
                    413,
                    error_body("payload_too_large", "Request body is too large.", request_id),
                )
        except Exception:
            self.metrics.count("unhandled_errors")
            self.logger.exception(
                "unhandled_exception request_id=%s method=%s path=%s", request_id, method, path
            )
            if not state["started"]:
                await respond(
                    500,
                    error_body("internal_error", "Internal server error.", request_id),
                )
        finally:
            duration_ms = (time.perf_counter() - started) * 1000
            route_path = route_label(path)
            self.metrics.observe(f"{method} {route_path}", int(state["status"]), duration_ms)
            log_event(
                self.logger, logging.INFO, "request",
                request_id=request_id, method=method, path=route_path,
                status=state["status"], duration_ms=round(duration_ms, 1),
            )
