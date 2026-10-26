"""The `none` provider: no LLM. Every agent must produce its proposal through its rule path."""

from __future__ import annotations

from backend.modules.agents import schemas
from backend.modules.agents.providers.base import ProviderUnavailableError


class NoneProvider:
    name = "none"
    model: str | None = None
    detail = "no LLM configured; agents use their rule-based path"

    def available(self) -> bool:
        return False

    def complete(
        self, messages: list[schemas.LLMMessage], *, json_schema: dict[str, object] | None = None
    ) -> schemas.LLMResponse:
        raise ProviderUnavailableError("provider 'none' has no LLM; use the rule-based path")
