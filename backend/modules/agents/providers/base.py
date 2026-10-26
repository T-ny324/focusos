"""Provider contract and errors. Backends live next to this file; `get_provider` picks one."""

from __future__ import annotations

from typing import Protocol

from backend.modules.agents import schemas


class ProviderError(Exception):
    """A completion failed: network error, non-200 status, timeout or a malformed payload."""


class ProviderUnavailableError(ProviderError):
    """The provider cannot complete at all (`none`, or a backend that is not reachable)."""


class LLMProvider(Protocol):
    """One chat completion. `available()` never raises; `complete()` raises ProviderError."""

    name: str
    model: str | None

    def available(self) -> bool: ...

    def complete(
        self, messages: list[schemas.LLMMessage], *, json_schema: dict[str, object] | None = None
    ) -> schemas.LLMResponse: ...


def provider_detail(provider: LLMProvider) -> str | None:
    """Human-readable status: the last error or where the model lives. Optional on a backend."""
    detail = getattr(provider, "detail", None)
    return detail if isinstance(detail, str) else None
