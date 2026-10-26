"""Ollama backend: a local HTTP server. `GET /api/tags` to check, `POST /api/chat` to complete."""

from __future__ import annotations

from time import perf_counter
from typing import Any

import httpx

from backend.modules.agents import schemas
from backend.modules.agents.providers.base import ProviderError

TEMPERATURE = 0.3


def bare_model_name(name: str) -> str:
    """`llama3.2:latest` and `llama3.2` are the same model."""
    return name.removesuffix(":latest")


class OllamaProvider:
    name = "ollama"

    def __init__(
        self, base_url: str, model: str, timeout: float, *, client: httpx.Client | None = None
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model: str | None = model
        self.timeout = timeout
        self._client = client or httpx.Client(timeout=timeout)
        self.last_error: str | None = None

    @property
    def detail(self) -> str:
        return self.last_error or f"{self.model} at {self.base_url}"

    def available(self) -> bool:
        """True when the server answers and lists the configured model. Never raises."""
        try:
            data = self._request("GET", "/api/tags")
        except ProviderError as exc:
            self.last_error = str(exc)
            return False
        names = _model_names(data)
        if bare_model_name(self.model or "") in names:
            self.last_error = None
            return True
        have = ", ".join(sorted(names)) or "none"
        self.last_error = f"model {self.model!r} not found at {self.base_url} (have: {have})"
        return False

    def complete(
        self, messages: list[schemas.LLMMessage], *, json_schema: dict[str, object] | None = None
    ) -> schemas.LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {"temperature": TEMPERATURE},
        }
        if json_schema is not None:
            payload["format"] = "json"
        started = perf_counter()
        try:
            data = self._request("POST", "/api/chat", json=payload)
            message = data.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, str):
                raise ProviderError("ollama: response has no message.content")
        except ProviderError as exc:
            self.last_error = str(exc)
            raise
        self.last_error = None
        model = data.get("model")
        return schemas.LLMResponse(
            text=content,
            model=model if isinstance(model, str) else self.model,
            provider=self.name,
            duration_ms=int((perf_counter() - started) * 1000),
            raw=data,
        )

    def _request(
        self, method: str, path: str, *, json: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        try:
            response = self._client.request(method, url, json=json, timeout=self.timeout)
        except httpx.HTTPError as exc:  # connect/read errors and timeouts
            raise ProviderError(f"ollama: {type(exc).__name__} on {path}: {exc}") from exc
        if response.status_code != 200:
            raise ProviderError(
                f"ollama: HTTP {response.status_code} from {path}: {response.text[:200]}"
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError(f"ollama: non-JSON response from {path}") from exc
        if not isinstance(data, dict):
            raise ProviderError(f"ollama: unexpected payload from {path}")
        return data


def _model_names(tags: dict[str, Any]) -> set[str]:
    models = tags.get("models")
    names: set[str] = set()
    if not isinstance(models, list):
        return names
    for entry in models:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name") or entry.get("model")
        if isinstance(name, str):
            names.add(bare_model_name(name))
    return names
