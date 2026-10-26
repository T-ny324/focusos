"""Providers: none, ollama (through httpx.MockTransport), the anthropic stub, the factory."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from backend.core.settings import get_settings, reset_settings_cache
from backend.modules.agents import schemas
from backend.modules.agents.providers import (
    AnthropicProvider,
    NoneProvider,
    OllamaProvider,
    ProviderError,
    ProviderUnavailableError,
    get_provider,
    provider_detail,
)
from backend.modules.agents.providers.ollama import bare_model_name

Handler = Callable[[httpx.Request], httpx.Response]
MSGS = [
    schemas.LLMMessage(role="system", content="s"),
    schemas.LLMMessage(role="user", content="u"),
]
BASE = "http://ollama.test:11434"


def ollama(handler: Handler, model: str = "llama3.2", timeout: float = 1.5) -> OllamaProvider:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OllamaProvider(BASE + "/", model, timeout, client=client)


def tags(*names: str) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET" and request.url == f"{BASE}/api/tags"
        return httpx.Response(200, json={"models": [{"name": n, "model": n} for n in names]})

    return handler


def test_none_provider_is_never_available_and_cannot_complete() -> None:
    provider = NoneProvider()
    assert (provider.name, provider.model, provider.available()) == ("none", None, False)
    with pytest.raises(ProviderUnavailableError):
        provider.complete(MSGS)
    assert issubclass(ProviderUnavailableError, ProviderError)
    assert "rule" in (provider_detail(provider) or "")


def test_bare_model_name() -> None:
    assert bare_model_name("llama3.2:latest") == "llama3.2"
    assert bare_model_name("llama3.2") == "llama3.2"
    assert bare_model_name("llama3.2:3b") == "llama3.2:3b"


@pytest.mark.parametrize(
    ("listed", "configured", "expected"),
    [
        (("llama3.2:latest",), "llama3.2", True),
        (("llama3.2",), "llama3.2:latest", True),
        (("deepseek-v3.1:671b-cloud", "llama3.2:latest"), "llama3.2", True),
        (("llama3.1:latest",), "llama3.2", False),
        (("llama3.2:3b",), "llama3.2", False),
        ((), "llama3.2", False),
    ],
)
def test_available_matches_model_name_ignoring_latest(
    listed: tuple[str, ...], configured: str, expected: bool
) -> None:
    provider = ollama(tags(*listed), model=configured)
    assert provider.available() is expected
    if expected:
        assert provider.last_error is None and provider.detail == f"{configured} at {BASE}"
    else:
        assert provider.last_error is not None and "not found" in provider.last_error
        assert provider.detail == provider.last_error


def test_available_is_false_when_server_is_down_or_odd() -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    provider = ollama(down)
    assert provider.available() is False and "ConnectError" in provider.detail
    provider = ollama(lambda _r: httpx.Response(500, text="boom"))
    assert provider.available() is False and "HTTP 500" in provider.detail
    assert ollama(lambda _r: httpx.Response(200, json={"models": "nope"})).available() is False
    assert ollama(lambda _r: httpx.Response(200, json=[1, 2])).available() is False
    assert ollama(lambda _r: httpx.Response(200, json={"models": [3]})).available() is False


def test_complete_posts_chat_and_parses_the_reply() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST" and request.url == f"{BASE}/api/chat"
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": "llama3.2:latest",
                "message": {"role": "assistant", "content": '{"text": "Open the file."}'},
                "done": True,
                "total_duration": 5,
            },
        )

    provider = ollama(handler)
    out = provider.complete(MSGS, json_schema={"type": "object"})
    assert out.text == '{"text": "Open the file."}'
    assert (out.model, out.provider) == ("llama3.2:latest", "ollama")
    assert out.duration_ms >= 0 and out.raw is not None and out.raw["done"] is True
    body = seen["body"]
    assert body["model"] == "llama3.2" and body["stream"] is False and body["format"] == "json"
    assert body["options"] == {"temperature": 0.3}
    assert body["messages"] == [
        {"role": "system", "content": "s"},
        {"role": "user", "content": "u"},
    ]
    assert provider.last_error is None
    provider.complete(MSGS)  # no schema → no "format" key
    assert "format" not in seen["body"]


def test_complete_falls_back_to_configured_model_name() -> None:
    reply = {"message": {"role": "assistant", "content": "hi"}}
    out = ollama(lambda _r: httpx.Response(200, json=reply)).complete(MSGS)
    assert out.model == "llama3.2" and out.text == "hi"


def test_complete_errors_become_provider_error() -> None:
    with pytest.raises(ProviderError, match="HTTP 404"):
        ollama(lambda _r: httpx.Response(404, text="no such model")).complete(MSGS)

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    provider = ollama(slow)
    with pytest.raises(ProviderError, match="ReadTimeout"):
        provider.complete(MSGS)
    assert provider.last_error is not None and "ReadTimeout" in provider.last_error
    with pytest.raises(ProviderError, match=r"message\.content"):
        ollama(lambda _r: httpx.Response(200, json={"model": "x"})).complete(MSGS)
    with pytest.raises(ProviderError, match=r"message\.content"):
        ollama(lambda _r: httpx.Response(200, json={"message": "flat"})).complete(MSGS)
    with pytest.raises(ProviderError, match="non-JSON"):
        ollama(lambda _r: httpx.Response(200, text="<html>")).complete(MSGS)
    with pytest.raises(ProviderError, match="unexpected payload"):
        ollama(lambda _r: httpx.Response(200, json=["x"])).complete(MSGS)


def test_anthropic_is_an_m4_stub() -> None:
    provider = AnthropicProvider("key", "claude-x")
    assert provider.available() is False and provider.model == "claude-x"
    assert provider_detail(provider) == "anthropic provider: M4"
    with pytest.raises(NotImplementedError, match="M4"):
        provider.complete(MSGS)


def test_get_provider_follows_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    assert isinstance(get_provider(), NoneProvider)  # the test environment
    monkeypatch.setenv("FOCUSOS_LLM_PROVIDER", "ollama")
    monkeypatch.setenv("FOCUSOS_OLLAMA_MODEL", "phi3")
    monkeypatch.setenv("FOCUSOS_OLLAMA_BASE_URL", "http://127.0.0.1:11434/")
    monkeypatch.setenv("FOCUSOS_LLM_TIMEOUT_SECONDS", "7.5")
    reset_settings_cache()
    provider = get_provider()
    assert isinstance(provider, OllamaProvider)
    assert (provider.model, provider.base_url, provider.timeout) == (
        "phi3",
        "http://127.0.0.1:11434",
        7.5,
    )
    monkeypatch.setenv("FOCUSOS_LLM_PROVIDER", "anthropic")
    reset_settings_cache()
    assert isinstance(get_provider(get_settings()), AnthropicProvider)
