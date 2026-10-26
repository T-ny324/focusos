"""Agents service — public interface.

M1: provider abstraction (`none`, `ollama`), run log, CoachAgent (smallest next action on
BlockSkipped; blunt observation on DayShutdown).
M4: PlannerAgent, ReviewAgent, ProfilerAgent, CurriculumAgent, `anthropic` provider.

Design:
- `LLMProvider.complete(messages, *, json_schema=None) -> LLMResponse`; backends in `providers/`.
- `Agent.run(context) -> Proposal` — every agent has a deterministic rule-based path that works with
  provider `none`; an LLM only *enriches* the output.
- Prompts live in `prompts/<agent>.v<N>.md`; `prompt_version` is logged on every run.
"""

from __future__ import annotations

from typing import Protocol

from sqlalchemy.orm import Session

from backend.core.events import EventBus
from backend.core.types import AgentName, ProposalStatus
from backend.modules.agents import schemas


class LLMProvider(Protocol):
    name: str
    model: str | None

    def available(self) -> bool: ...

    def complete(
        self, messages: list[schemas.LLMMessage], *, json_schema: dict[str, object] | None = None
    ) -> schemas.LLMResponse: ...


class AgentsService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def provider_info(self) -> schemas.ProviderInfo:
        raise NotImplementedError("agents.provider_info: M1")

    def run(self, data: schemas.RunRequest) -> schemas.AgentRunOut:
        """Runs synchronously; the router uses a background task when the provider is an LLM."""
        raise NotImplementedError("agents.run: M1")

    def list_runs(
        self, *, agent: AgentName | None = None, limit: int = 50
    ) -> list[schemas.AgentRunOut]:
        raise NotImplementedError("agents.list_runs: M1")

    def list_proposals(
        self, *, status: ProposalStatus | None = ProposalStatus.PROPOSED, limit: int = 50
    ) -> list[schemas.ProposalOut]:
        raise NotImplementedError("agents.list_proposals: M1")

    def decide(self, proposal_id: int, data: schemas.DecideRequest) -> schemas.ProposalOut:
        """Accept → apply via the target module's service (e.g. planner.save_plan).

        Publishes ProposalDecided.
        """
        raise NotImplementedError("agents.decide: M1")


def register_events(bus: EventBus) -> None:
    """M1: CoachAgent subscribes to BlockSkipped and DayShutdown."""
    return None
