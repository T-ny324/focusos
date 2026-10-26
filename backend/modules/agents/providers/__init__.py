"""LLM providers. `get_provider(settings)` is the only factory; agents never pick a backend."""

from __future__ import annotations

import httpx

from backend.core.settings import Settings, get_settings
from backend.modules.agents.providers.anthropic import AnthropicProvider
from backend.modules.agents.providers.base import (
    LLMProvider,
    ProviderError,
    ProviderUnavailableError,
    provider_detail,
)
from backend.modules.agents.providers.none import NoneProvider
from backend.modules.agents.providers.ollama import OllamaProvider

__all__ = [
    "AnthropicProvider",
    "LLMProvider",
    "NoneProvider",
    "OllamaProvider",
    "ProviderError",
    "ProviderUnavailableError",
    "get_provider",
    "provider_detail",
]


def get_provider(
    settings: Settings | None = None, *, client: httpx.Client | None = None
) -> LLMProvider:
    """Build the provider named by `FOCUSOS_LLM_PROVIDER`; `client` is for test transports."""
    s = settings or get_settings()
    if s.llm_provider == "ollama":
        return OllamaProvider(
            s.ollama_base_url, s.ollama_model, s.llm_timeout_seconds, client=client
        )
    if s.llm_provider == "anthropic":
        return AnthropicProvider(s.anthropic_api_key, s.anthropic_model)
    return NoneProvider()
