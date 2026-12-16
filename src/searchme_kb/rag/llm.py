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
    """Answer-model provider. Implementations: Ollama, OpenAI-compatible, unavailable.

    Callers (``/api/ask``, the agent's optional synthesis step) depend only on this
    protocol; credentials never leave the concrete client.
    """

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

    def status(self) -> dict[str, Any]:
        """Reachability report. Must not raise and must not contain secrets."""
        ...


PROVIDER_ALIASES = {
    "ollama": "ollama",
    "openai_compatible": "openai_compatible",
    "openai-compatible": "openai_compatible",
    "openai": "openai_compatible",
    "": "none",
    "none": "none",
    "disabled": "none",
}


def canonical_provider(name: str) -> str:
    """Normalize a configured provider name, or return it unchanged if unknown."""
    key = (name or "").strip().lower()
    return PROVIDER_ALIASES.get(key, key)


def _redact(text: str, secret: str) -> str:
    return text.replace(secret, "[redacted]") if secret else text


class UnavailableLLM:
    model = "none"
    provider = "none"

    def __init__(self, reason: str = "") -> None:
        self.reason = reason or "answer model is not configured; set LLM_PROVIDER"

    def complete(self, **_: Any) -> LLMResponse:
        raise LLMError(self.reason)

    def status(self) -> dict[str, Any]:
        return {"provider": self.provider, "model": self.model, "configured": False,
                "reachable": False, "detail": self.reason}


def _get_json(url: str, timeout: float, headers: dict[str, str] | None = None) -> tuple[int, Any]:
    request = urllib.request.Request(url, headers=headers or {}, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
            status = response.status
    except urllib.error.HTTPError as exc:
        return exc.code, None
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, None


class OllamaClient:
    """Local inference through Ollama's ``/api/chat`` endpoint. No API key is used."""

    provider = "ollama"

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:11434",
        model: str = "qwen2.5:7b",
        timeout: float = 30.0,
        temperature: float = 0.0,
        max_tokens: int = 700,
    ) -> None:
        if not model:
            raise ValueError("OLLAMA_MODEL is required")
        self.base_url = (base_url or "http://localhost:11434").rstrip("/")
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens

    def _hint(self) -> str:
        return f"start Ollama (`ollama serve`) and run `ollama pull {self.model}`"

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
            "stream": False,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "options": {
                "temperature": self.temperature if temperature is None else temperature,
                "num_predict": self.max_tokens if max_tokens is None else max_tokens,
            },
        }
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:200]
            if exc.code == 404:
                raise LLMError(
                    f"Ollama model '{self.model}' was not found; run `ollama pull {self.model}`"
                ) from exc
            raise LLMError(f"Ollama request failed with HTTP {exc.code}: {detail}") from exc
        except TimeoutError as exc:
            raise LLMError(
                f"Ollama did not answer within {self.timeout:g}s; raise LLM_TIMEOUT_SECONDS "
                "or use a smaller model"
            ) from exc
        except (urllib.error.URLError, OSError) as exc:
            if isinstance(getattr(exc, "reason", None), TimeoutError):
                raise LLMError(
                    f"Ollama did not answer within {self.timeout:g}s; raise LLM_TIMEOUT_SECONDS"
                ) from exc
            raise LLMError(f"Ollama is not reachable at {self.base_url}; {self._hint()}") from exc

        try:
            data = json.loads(body)
        except ValueError as exc:
            raise LLMError("Ollama returned a response that is not valid JSON") from exc
        if isinstance(data, dict) and data.get("error"):
            raise LLMError(f"Ollama reported an error: {str(data['error'])[:200]}")
        try:
            content = data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise LLMError("Ollama returned a response without message content") from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMError("Ollama returned empty content")
        usage = {
            key: data[key]
            for key in ("prompt_eval_count", "eval_count", "total_duration")
            if isinstance(data.get(key), int)
        }
        return LLMResponse(
            text=content.strip(),
            model=str(data.get("model") or self.model),
            provider=self.provider,
            usage=usage,
            finish_reason=data.get("done_reason"),
        )

    def status(self) -> dict[str, Any]:
        base = {"provider": self.provider, "model": self.model, "configured": True}
        try:
            code, data = _get_json(f"{self.base_url}/api/tags", min(self.timeout, 3.0))
        except Exception:
            return {**base, "reachable": False, "model_available": None,
                    "detail": f"Ollama is not reachable; {self._hint()}"}
        if code != 200 or not isinstance(data, dict):
            return {**base, "reachable": False, "model_available": None,
                    "detail": f"Ollama answered HTTP {code} to the status probe"}
        names = {str(m.get("name", "")) for m in data.get("models", []) if isinstance(m, dict)}
        wanted = self.model if ":" in self.model else f"{self.model}:latest"
        available = wanted in names
        detail = "ok" if available else f"model not installed; run `ollama pull {self.model}`"
        return {**base, "reachable": True, "model_available": available, "detail": detail}


class OpenAICompatibleClient:
    """Small OpenAI-compatible chat-completions client using the standard library."""

    provider = "openai_compatible"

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
            detail = _redact(detail, self._api_key)
            raise LLMError(f"LLM request failed with HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LLMError(f"LLM request failed: {_redact(str(exc), self._api_key)}") from exc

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


    def status(self) -> dict[str, Any]:
        base = {"provider": self.provider, "model": self.model, "configured": True,
                "api_key_configured": bool(self._api_key)}
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        try:
            code, _ = _get_json(f"{self.base_url}/models", min(self.timeout, 3.0), headers)
        except Exception:
            return {**base, "reachable": False, "detail": "endpoint is not reachable"}
        if code in (401, 403):
            return {**base, "reachable": True, "detail": "endpoint reachable but rejected the credentials"}
        if code >= 500:
            return {**base, "reachable": False, "detail": f"endpoint answered HTTP {code}"}
        return {**base, "reachable": True, "detail": "ok"}


def build_llm(settings: Settings) -> LLMClient:
    provider = canonical_provider(settings.llm_provider)
    if provider == "none":
        return UnavailableLLM()
    if provider == "ollama":
        return OllamaClient(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout=settings.llm_timeout_seconds,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
        )
    if provider != "openai_compatible":
        return UnavailableLLM(
            f"unsupported LLM_PROVIDER '{settings.llm_provider[:40]}'; use 'ollama' or 'openai_compatible'"
        )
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
