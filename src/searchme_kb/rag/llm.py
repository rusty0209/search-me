"""LLM client and optional query rewriting.

The backend owns credentials. The browser never receives a key: the API calls this
client server-side and responses expose only provider and model names.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..config import Settings
from .prompts import build_rewrite_prompt
from .text import normalize_query


class LLMError(RuntimeError):
    """Raised when the answer model is unavailable or returns an unusable response."""


@dataclass
class LLMResponse:
    text: str
    model: str
    provider: str
    usage: dict[str, Any] = field(default_factory=dict)
    finish_reason: str | None = None


class LLMClient(Protocol):
    model: str
    provider: str

    def complete(
        self,
        *,
        system: str,
        user: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse: ...


class UnavailableLLM:
    model = "none"
    provider = "none"

    def complete(self, **_: Any) -> LLMResponse:
        raise LLMError("answer model is not configured; set LLM_PROVIDER and LLM_MODEL")


class OpenAICompatibleClient:
    """Small OpenAI-compatible chat-completions client using the standard library."""

    provider = "openai-compatible"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout: float = 30.0,
        temperature: float = 0.0,
        max_tokens: int = 700,
    ) -> None:
        if not base_url:
            raise ValueError("LLM_BASE_URL is required")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._api_key = api_key
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens

    def complete(
        self,
        *,
        system: str,
        user: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": self.max_tokens if max_tokens is None else max_tokens,
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        if self._api_key:
            request.add_header("Authorization", f"Bearer {self._api_key}")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise LLMError(f"LLM request failed with HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LLMError(f"LLM request failed: {exc}") from exc

        try:
            data = json.loads(body)
            choice = data["choices"][0]
            content = choice["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("LLM returned a response without message content") from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMError("LLM returned empty content")
        return LLMResponse(
            text=content.strip(),
            model=str(data.get("model") or self.model),
            provider=self.provider,
            usage=dict(data.get("usage") or {}),
            finish_reason=choice.get("finish_reason"),
        )


def build_llm(settings: Settings) -> LLMClient:
    if settings.llm_provider.strip().lower() in {"", "none", "disabled"}:
        return UnavailableLLM()
    return OpenAICompatibleClient(
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        timeout=settings.llm_timeout_seconds,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
    )


class QueryRewriter(Protocol):
    model: str

    def rewrite(self, query: str) -> list[str]: ...


class NoopRewriter:
    model = "none"

    def rewrite(self, query: str) -> list[str]:
        return []


class LLMQueryRewriter:
    """Optional query expansion/rewriting. Retrieval still works if this fails."""

    def __init__(self, llm: LLMClient, *, max_queries: int = 2) -> None:
        self.llm = llm
        self.model = getattr(llm, "model", "none")
        self.max_queries = max(1, max_queries)

    def rewrite(self, query: str) -> list[str]:
        system, user = build_rewrite_prompt(query, self.max_queries)
        response = self.llm.complete(system=system, user=user, temperature=0.0)
        queries: list[str] = []
        for line in response.text.splitlines():
            candidate = line.strip().lstrip("-*0123456789. ").strip()
            candidate = normalize_query(candidate)
            if not candidate or candidate.casefold() == query.casefold():
                continue
            if len(candidate) > 300:
                continue
            if candidate not in queries:
                queries.append(candidate)
            if len(queries) >= self.max_queries:
                break
        return queries


def build_rewriter(settings: Settings, llm: LLMClient) -> QueryRewriter:
    if not settings.query_rewrite_enabled:
        return NoopRewriter()
    return LLMQueryRewriter(llm, max_queries=settings.query_rewrite_max_queries)
