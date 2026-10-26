"""Agent contract.

Every agent has a deterministic rule-based path that always produces a proposal; an LLM only
*enriches* it. `ask_for_text` is the shared enrichment step: it never raises, so a provider that is
down, slow or talking nonsense simply leaves the rule-based text in place (the failure is recorded
on the run's `error`).
"""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, ClassVar

from sqlalchemy.orm import Session

from backend.core.types import AgentName, ProposalKind
from backend.modules.agents.prompts import Prompt
from backend.modules.agents.providers.base import LLMProvider, provider_detail
from backend.modules.agents.schemas import AgentContext

logger = logging.getLogger(__name__)

TEXT_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
}


class AgentInputError(ValueError):
    """The context does not identify what the agent needs (e.g. an unknown block)."""


@dataclass(frozen=True)
class ProposalDraft:
    """What an agent returns; the service turns it into an AgentRun + Proposal row."""

    kind: ProposalKind
    title: str
    summary: str
    payload: dict[str, Any]
    inputs_summary: dict[str, Any]
    output_raw: str | None = None
    error: str | None = None  # LLM failure, if any — the rule path still produced the proposal


@dataclass(frozen=True)
class LLMText:
    """Outcome of asking for `{"text": "..."}`. `text` is None when the caller must fall back."""

    text: str | None
    raw: str | None
    error: str | None

    @property
    def source(self) -> str:
        return "llm" if self.text is not None else "rule"


def parse_text_json(raw: str) -> str:
    """Pull `text` out of a model reply; tolerates code fences and prose around the object."""
    candidate = raw.strip()
    try:
        data = json.loads(candidate)
    except ValueError:
        start, end = candidate.find("{"), candidate.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("no JSON object in reply") from None
        try:
            data = json.loads(candidate[start : end + 1])
        except ValueError as exc:
            raise ValueError(f"malformed JSON: {exc}") from None
    if not isinstance(data, dict) or not isinstance(data.get("text"), str):
        raise ValueError('reply is not {"text": "..."}')
    return str(data["text"])


def ask_for_text(
    provider: LLMProvider,
    prompt: Prompt,
    *,
    max_chars: int,
    check: Callable[[str], str | None] | None = None,
    **values: object,
) -> LLMText:
    """Ask the provider for one line of text. Never raises.

    `check(text)` may return a rejection reason. Provider `none` is skipped silently (no error);
    any other provider that is unavailable, fails or returns bad JSON is recorded in `error`.
    """
    if provider.name == "none":
        return LLMText(None, None, None)
    try:
        if not provider.available():
            detail = provider_detail(provider) or "no detail"
            return LLMText(None, None, f"{provider.name} unavailable: {detail}")
        response = provider.complete(prompt.messages(**values), json_schema=TEXT_SCHEMA)
    except Exception as exc:  # ProviderError, an M4 stub, anything: the rule path must win
        logger.warning("llm call failed on %s: %s", provider.name, exc)
        return LLMText(None, None, f"{provider.name}: {exc}")
    try:
        text = " ".join(parse_text_json(response.text).split())
    except ValueError as exc:
        return LLMText(None, response.text, f"{provider.name}: invalid reply: {exc}")
    if not text:
        return LLMText(None, response.text, f"{provider.name}: empty text")
    if len(text) > max_chars:
        return LLMText(
            None, response.text, f"{provider.name}: text too long ({len(text)} > {max_chars})"
        )
    reason = check(text) if check is not None else None
    if reason is not None:
        return LLMText(None, response.text, f"{provider.name}: rejected: {reason}")
    return LLMText(text, response.text, None)


class Agent(ABC):
    name: ClassVar[AgentName]
    prompt_version: ClassVar[str] = "v1"

    @abstractmethod
    def run(self, ctx: AgentContext, session: Session, provider: LLMProvider) -> ProposalDraft:
        """Read everything through module services; return a draft, never write."""
