"""Agents service — public interface.

M1: provider abstraction (`none`, `ollama`), run log, CoachAgent (smallest next action on
BlockSkipped; blunt observation on DayShutdown).
M4: PlannerAgent, ReviewAgent, ProfilerAgent, CurriculumAgent, `anthropic` provider.

Design:
- `LLMProvider.complete(messages, *, json_schema=None) -> LLMResponse`; backends in `providers/`.
- `Agent.run(ctx, session, provider) -> ProposalDraft` — every agent has a deterministic rule-based
  path that works with provider `none`; an LLM only *enriches* the output.
- Prompts live in `prompts/<agent>.v<N>.md`; `prompt_version` is logged on every run.
- Every run is logged (`AgentRun`), with its proposal if the agent produced one. An LLM failure is
  recorded in `error` while the run still succeeds via the rule path; an agent crash is recorded
  as a run with `error` and no proposal (never a 500).
- `decide` is the only write path: accept/reject, then apply through the target module's service.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from time import perf_counter
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session, selectinload

from backend.core.clock import day_key_for, now_utc
from backend.core.domain_events import ProposalDecided
from backend.core.events import EventBus, bus
from backend.core.types import AgentName, ProposalKind, ProposalStatus
from backend.modules.agents import schemas
from backend.modules.agents.agents import Agent, AgentInputError, ProposalDraft, agent_registry
from backend.modules.agents.models import AgentRun, Proposal
from backend.modules.agents.providers import LLMProvider, get_provider, provider_detail
from backend.modules.planner.schemas import SmallestNextAction
from backend.modules.planner.service import PlannerService

__all__ = [
    "AgentInputError",
    "AgentNotAvailableError",
    "AgentsError",
    "AgentsService",
    "LLMProvider",
    "ProposalNotFoundError",
    "ProposalStateError",
    "register_events",
]

logger = logging.getLogger(__name__)


class AgentsError(Exception):
    pass


class ProposalNotFoundError(AgentsError, LookupError):
    def __init__(self, proposal_id: int) -> None:
        super().__init__(f"proposal {proposal_id} not found")
        self.proposal_id = proposal_id


class ProposalStateError(AgentsError):
    """The proposal was already decided."""


class AgentNotAvailableError(AgentsError):
    """The agent is not built yet (M4)."""


class AgentsService:
    def __init__(
        self,
        session: Session,
        *,
        provider: LLMProvider | None = None,
        agents: Mapping[AgentName, Agent] | None = None,
    ) -> None:
        self.session = session
        self._provider = provider
        self._agents = agents

    @property
    def provider(self) -> LLMProvider:
        if self._provider is None:
            self._provider = get_provider()
        return self._provider

    def _agent(self, name: AgentName) -> Agent:
        registry = self._agents if self._agents is not None else agent_registry()
        agent = registry.get(name)
        if agent is None:
            raise AgentNotAvailableError(f"{name.value} agent: M4")
        return agent

    # --- provider ---------------------------------------------------------------
    def provider_info(self) -> schemas.ProviderInfo:
        provider = self.provider
        try:
            available = provider.available()
        except Exception as exc:  # a backend must not take the settings page down
            logger.exception("provider %s availability check crashed", provider.name)
            return schemas.ProviderInfo(
                provider=provider.name, model=provider.model, available=False, detail=str(exc)
            )
        return schemas.ProviderInfo(
            provider=provider.name,
            model=provider.model,
            available=available,
            detail=provider_detail(provider),
        )

    # --- runs -------------------------------------------------------------------
    def run(self, data: schemas.RunRequest) -> schemas.AgentRunOut:
        """Runs synchronously and logs the run. Raises AgentInputError (bad context) and
        AgentNotAvailableError (M4 agent); any other agent failure is logged on the run."""
        agent = self._agent(data.agent)
        provider = self.provider
        started = perf_counter()
        draft: ProposalDraft | None = None
        crash: str | None = None
        try:
            draft = agent.run(data.context, self.session, provider)
        except AgentInputError:
            self.session.rollback()
            raise
        except Exception as exc:
            logger.exception("agent %s crashed", data.agent.value)
            self.session.rollback()
            crash = f"{type(exc).__name__}: {exc}"
        duration_ms = int((perf_counter() - started) * 1000)
        now = now_utc()
        day_key = data.context.day_key or day_key_for(now)
        inputs = draft.inputs_summary if draft else data.context.model_dump(mode="json")
        run = AgentRun(
            agent=data.agent,
            provider=provider.name,
            model=provider.model,
            prompt_version=agent.prompt_version,
            inputs_summary=json.dumps(inputs, ensure_ascii=False, default=str),
            output_raw=draft.output_raw if draft else None,
            duration_ms=duration_ms,
            error=draft.error if draft else crash,
            day_key=day_key,
            created_at=now,
        )
        if draft is not None:
            run.proposal = Proposal(
                agent=data.agent,
                kind=draft.kind,
                title=draft.title,
                summary=draft.summary,
                payload=draft.payload,
                status=ProposalStatus.PROPOSED,
                day_key=day_key,
                created_at=now,
            )
        self.session.add(run)
        self.session.commit()
        return schemas.AgentRunOut.model_validate(run)

    def list_runs(
        self, *, agent: AgentName | None = None, limit: int = 50
    ) -> list[schemas.AgentRunOut]:
        """Newest first."""
        stmt = (
            select(AgentRun)
            .options(selectinload(AgentRun.proposal))
            .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
            .limit(limit)
        )
        if agent is not None:
            stmt = stmt.where(AgentRun.agent == agent)
        return [schemas.AgentRunOut.model_validate(r) for r in self.session.scalars(stmt).all()]

    # --- proposals --------------------------------------------------------------
    def list_proposals(
        self, *, status: ProposalStatus | None = ProposalStatus.PROPOSED, limit: int = 50
    ) -> list[schemas.ProposalOut]:
        """Newest first. `status=None` lists every proposal."""
        stmt = (
            select(Proposal).order_by(Proposal.created_at.desc(), Proposal.id.desc()).limit(limit)
        )
        if status is not None:
            stmt = stmt.where(Proposal.status == status)
        return [schemas.ProposalOut.model_validate(r) for r in self.session.scalars(stmt).all()]

    def decide(self, proposal_id: int, data: schemas.DecideRequest) -> schemas.ProposalOut:
        """proposed → accepted | rejected. An accepted `next_action` is applied through
        `planner.smallest_next_action` → applied (or failed, with the error recorded — never a
        500). `edited_payload` replaces the payload before applying. Publishes ProposalDecided."""
        row = self.session.get(Proposal, proposal_id)
        if row is None:
            raise ProposalNotFoundError(proposal_id)
        new_status = ProposalStatus.ACCEPTED if data.accept else ProposalStatus.REJECTED
        values: dict[str, Any] = {"status": new_status, "decided_at": now_utc()}
        if data.edited_payload is not None:
            values["payload"] = data.edited_payload
        # Atomic claim: only one decision can move the row out of `proposed`, however many
        # tabs or double-clicks race for it. Losers see the row's final status in the 409.
        result = self.session.execute(
            update(Proposal)
            .where(Proposal.id == proposal_id, Proposal.status == ProposalStatus.PROPOSED)
            .values(**values)
        )
        assert isinstance(result, CursorResult)  # DML always yields a CursorResult
        claimed = result.rowcount
        self.session.commit()  # the decision is durable even if applying fails
        self.session.refresh(row)
        if claimed != 1:
            raise ProposalStateError(f"proposal {proposal_id} is already {row.status.value}")

        if data.accept:
            try:
                applied = self._apply(row)
            except Exception as exc:
                logger.exception("applying proposal %s failed", proposal_id)
                self.session.rollback()  # discard the target module's partial work
                row.status = ProposalStatus.FAILED
                row.error = f"{type(exc).__name__}: {exc}"
            else:
                if applied:
                    row.status = ProposalStatus.APPLIED
                    row.applied_at = now_utc()
            self.session.commit()

        bus.publish(
            ProposalDecided(
                proposal_id=row.id, agent=row.agent, kind=row.kind, accepted=data.accept
            )
        )
        return schemas.ProposalOut.model_validate(row)

    def _apply(self, row: Proposal) -> bool:
        """True when the proposal kind has a write path and it ran. Observations have none."""
        if row.kind != ProposalKind.NEXT_ACTION:
            return False
        payload = row.payload
        block_id, text = payload.get("block_id"), payload.get("text")
        if not isinstance(block_id, int) or not isinstance(text, str):
            raise ValueError("next_action payload needs 'block_id' (int) and 'text' (str)")
        action = SmallestNextAction(
            text=text,
            minutes=int(payload.get("minutes", 5)),
            start_now=bool(payload.get("start_now", False)),
        )
        PlannerService(self.session).smallest_next_action(block_id, action)
        return True


def register_events(bus: EventBus) -> None:
    """M1: CoachAgent subscribes to BlockSkipped and DayShutdown (handlers live in events.py)."""
    from backend.modules.agents.events import register_events as _register_events

    _register_events(bus)
