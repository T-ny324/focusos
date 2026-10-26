"""Anthropic Messages API backend — M4.

The class exists now so `FOCUSOS_LLM_PROVIDER=anthropic` degrades to the rule path (provider
reported as unavailable) instead of crashing the app.
"""

from __future__ import annotations

from backend.modules.agents import schemas


class AnthropicProvider:
    name = "anthropic"
    detail = "anthropic provider: M4"

    def __init__(self, api_key: str | None, model: str) -> None:
        self.api_key = api_key
        self.model: str | None = model

    def available(self) -> bool:
        return False

    def complete(
        self, messages: list[schemas.LLMMessage], *, json_schema: dict[str, object] | None = None
    ) -> schemas.LLMResponse:
        raise NotImplementedError("anthropic provider: M4")
