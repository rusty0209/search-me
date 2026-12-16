"""Structured logging and in-process metrics.

Logs never include request bodies, query strings, or headers: a search query can be
personal, and an Authorization or token header is a secret. Access log lines carry the
request ID, method, route path, status, and duration only.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any

LOGGER_NAME = "searchme"
_LATENCY_BUCKETS_MS = (25, 50, 100, 250, 500, 1000, 2500, 5000, 10000)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
            + f".{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra = getattr(record, "fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", *, json_logs: bool = False) -> logging.Logger:
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
    handler = logging.StreamHandler()
    if json_logs:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logger.addHandler(handler)
    return logger


def log_event(logger: logging.Logger, level: int, message: str, **fields: Any) -> None:
    # Plain-text mode appends fields so they are still visible without JSON.
    if not logger.isEnabledFor(level):
        return
    rendered = message
    if fields and not any(isinstance(h.formatter, JsonFormatter) for h in logger.handlers):
        rendered += " " + " ".join(f"{key}={value}" for key, value in fields.items())
    logger.log(level, rendered, extra={"fields": fields})


class Metrics:
    """Small thread-safe counters. Enough for a health dashboard, not a TSDB."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.started_at = time.time()
        self.requests: dict[str, int] = {}
        self.status_classes: dict[str, int] = {}
        self.rate_limited = 0
        self.rejected_too_large = 0
        self.unhandled_errors = 0
        self.latency_sum_ms = 0.0
        self.latency_count = 0
        self.latency_buckets = {str(bucket): 0 for bucket in _LATENCY_BUCKETS_MS}
        self.latency_buckets["+Inf"] = 0

    def observe(self, route: str, status: int, duration_ms: float) -> None:
        with self._lock:
            self.requests[route] = self.requests.get(route, 0) + 1
            klass = f"{status // 100}xx"
            self.status_classes[klass] = self.status_classes.get(klass, 0) + 1
            self.latency_sum_ms += duration_ms
            self.latency_count += 1
            for bucket in _LATENCY_BUCKETS_MS:
                if duration_ms <= bucket:
                    self.latency_buckets[str(bucket)] += 1
                    break
            else:
                self.latency_buckets["+Inf"] += 1

    def count(self, name: str) -> None:
        with self._lock:
            setattr(self, name, getattr(self, name) + 1)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            average = self.latency_sum_ms / self.latency_count if self.latency_count else 0.0
            return {
                "uptime_seconds": round(time.time() - self.started_at, 1),
                "requests_by_route": dict(sorted(self.requests.items())),
                "responses_by_class": dict(sorted(self.status_classes.items())),
                "rate_limited": self.rate_limited,
                "rejected_too_large": self.rejected_too_large,
                "unhandled_errors": self.unhandled_errors,
                "latency_ms": {
                    "average": round(average, 2),
                    "count": self.latency_count,
                    "buckets_le": dict(self.latency_buckets),
                },
            }
