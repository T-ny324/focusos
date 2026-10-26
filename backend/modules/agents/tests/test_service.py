"""AgentsService: run log, proposal listing, the decide state machine, provider info."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.domain_events import ProposalDecided
from backend.core.events import bus
from backend.core.types import AgentName, BlockStatus, ProposalKind, ProposalStatus, SkipReason
from backend.modules.agents import schemas
from backend.modules.agents.agents.coach import CoachAgent
from backend.modules.agents.models import AgentRun, Proposal
from backend.modules.agents.providers import ProviderError
from backend.modules.agents.service import (
    AgentInputError,
    AgentNotAvailableError,
    AgentsService,
    ProposalNotFoundError,
    ProposalStateError,
)
from backend.modules.agents.tests.conftest import (
    DAY,
    FakePlanner,
    FakeProvider,
    make_block,
    make_plan,
)


def coach_request(block_id: int | None = 7, **extra: Any) -> schemas.RunRequest:
    return schemas.RunRequest(
        agent=AgentName.COACH,
        context=schemas.AgentContext(day_key=DAY, block_id=block_id, extra=extra),
    )


def propose(svc: AgentsService, block_id: int | None = 7) -> schemas.ProposalOut:
    proposal = svc.run(coach_request(block_id)).proposal
    assert proposal is not None
    return proposal


def decided_events() -> list[ProposalDecided]:
    return [e for e in bus.published if isinstance(e, ProposalDecided)]


@pytest.fixture
def plan(fake_planner: type[FakePlanner]) -> type[FakePlanner]:
    fake_planner.plan = make_plan(
        [make_block(7, status=BlockStatus.SKIPPED, skip_reason=SkipReason.TIRED)]
    )
    return fake_planner


# --- run ------------------------------------------------------------------------


def test_run_logs_run_and_proposal(db: Session, plan: type[FakePlanner]) -> None:
    out = AgentsService(db).run(coach_request(reason="tired"))
    assert (out.agent, out.provider, out.model, out.prompt_version) == (
        AgentName.COACH,
        "none",
        None,
        "v1",
    )
    assert out.duration_ms >= 0 and out.error is None and out.output_raw is None
    inputs = json.loads(out.inputs_summary)
    assert inputs["block_id"] == 7 and inputs["reason"] == "tired" and inputs["day_key"] == DAY
    assert out.proposal is not None and out.proposal.run_id == out.id
    p = out.proposal
    assert (p.agent, p.kind, p.status) == (
        AgentName.COACH,
        ProposalKind.NEXT_ACTION,
        ProposalStatus.PROPOSED,
    )
    assert p.payload["source"] == "rule" and p.summary == p.payload["text"]
    assert p.decided_at is None and p.applied_at is None and p.error is None
    runs = db.scalars(select(AgentRun)).all()
    assert len(runs) == 1 and runs[0].day_key == DAY
    assert db.scalars(select(Proposal)).one().run_id == runs[0].id


def test_run_records_llm_failure_but_still_proposes(db: Session, plan: type[FakePlanner]) -> None:
    failing = FakeProvider(ProviderError("ollama: HTTP 500 from /api/chat"))
    out = AgentsService(db, provider=failing).run(coach_request())
    assert (out.provider, out.model) == ("fake", "fake-1")
    assert out.error is not None and "HTTP 500" in out.error
    assert out.proposal is not None and out.proposal.payload["source"] == "rule"

    llm = FakeProvider('{"text": "Open the file."}')
    out = AgentsService(db, provider=llm).run(coach_request())
    assert out.error is None and out.output_raw == '{"text": "Open the file."}'
    assert out.proposal is not None and out.proposal.payload["source"] == "llm"


def test_run_m4_agent_is_not_available(db: Session) -> None:
    with pytest.raises(AgentNotAvailableError, match="planner agent: M4"):
        AgentsService(db).run(schemas.RunRequest(agent=AgentName.PLANNER))
    assert db.scalars(select(AgentRun)).all() == []


def test_run_input_error_propagates_without_a_row(
    db: Session, fake_planner: type[FakePlanner]
) -> None:
    with pytest.raises(AgentInputError):
        AgentsService(db).run(coach_request(block_id=42))
    assert db.scalars(select(AgentRun)).all() == []


def test_run_agent_crash_is_logged_as_a_failed_run(
    db: Session, plan: type[FakePlanner], monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(self: CoachAgent, *args: object) -> None:
        raise RuntimeError("kaboom")

    monkeypatch.setattr(CoachAgent, "run", boom)
    out = AgentsService(db).run(coach_request())
    assert out.error == "RuntimeError: kaboom" and out.proposal is None
    assert json.loads(out.inputs_summary)["block_id"] == 7
    assert [r.id for r in AgentsService(db).list_runs()] == [out.id]


def test_list_runs_newest_first_with_filter_and_limit(db: Session, plan: type[FakePlanner]) -> None:
    svc = AgentsService(db)
    ids = [svc.run(coach_request()).id for _ in range(3)]
    assert [r.id for r in svc.list_runs()] == ids[::-1]
    assert [r.id for r in svc.list_runs(limit=2)] == ids[::-1][:2]
    assert [r.id for r in svc.list_runs(agent=AgentName.COACH)] == ids[::-1]
    assert svc.list_runs(agent=AgentName.REVIEW) == []
    assert all(r.proposal is not None for r in svc.list_runs())


# --- proposals ------------------------------------------------------------------


def test_list_proposals_filters_by_status(db: Session, plan: type[FakePlanner]) -> None:
    svc = AgentsService(db)
    a, b, c = propose(svc), propose(svc), propose(svc, block_id=None)
    assert [p.id for p in svc.list_proposals()] == [c.id, b.id, a.id]
    svc.decide(b.id, schemas.DecideRequest(accept=False))
    assert [p.id for p in svc.list_proposals()] == [c.id, a.id]
    assert [p.id for p in svc.list_proposals(status=ProposalStatus.REJECTED)] == [b.id]
    assert [p.id for p in svc.list_proposals(status=None)] == [c.id, b.id, a.id]
    assert [p.id for p in svc.list_proposals(status=None, limit=1)] == [c.id]


def test_decide_accept_applies_next_action_via_planner(
    db: Session, plan: type[FakePlanner]
) -> None:
    svc = AgentsService(db)
    p = propose(svc)
    out = svc.decide(p.id, schemas.DecideRequest(accept=True))
    assert out.status is ProposalStatus.APPLIED and out.error is None
    assert out.decided_at is not None and out.applied_at is not None
    assert out.applied_at >= out.decided_at
    [(block_id, action)] = plan.calls
    assert block_id == 7 and action.text == p.payload["text"]
    assert (action.minutes, action.start_now) == (5, False)
    [event] = decided_events()
    assert (event.proposal_id, event.agent, event.kind, event.accepted) == (
        p.id,
        AgentName.COACH,
        ProposalKind.NEXT_ACTION,
        True,
    )
    assert svc.list_proposals() == [] and svc.list_proposals(status=ProposalStatus.APPLIED)


def test_decide_accept_with_edited_payload_replaces_it_before_applying(
    db: Session, plan: type[FakePlanner]
) -> None:
    svc = AgentsService(db)
    p = propose(svc)
    edited = {**p.payload, "text": "Open the testbench and run it once.", "minutes": 10}
    edited["start_now"] = True
    out = svc.decide(p.id, schemas.DecideRequest(accept=True, edited_payload=edited))
    assert out.status is ProposalStatus.APPLIED and out.payload == edited
    [(_, action)] = plan.calls
    assert (action.text, action.minutes, action.start_now) == (
        "Open the testbench and run it once.",
        10,
        True,
    )


def test_decide_accept_apply_failure_is_recorded_not_raised(
    db: Session, plan: type[FakePlanner]
) -> None:
    svc = AgentsService(db)
    p = propose(svc)
    plan.fail_apply = LookupError("block 7 not found")
    out = svc.decide(p.id, schemas.DecideRequest(accept=True))
    assert out.status is ProposalStatus.FAILED and out.error == "LookupError: block 7 not found"
    assert out.decided_at is not None and out.applied_at is None
    assert [e.accepted for e in decided_events()] == [True]
    assert db.get(Proposal, p.id) is not None
    assert db.get(Proposal, p.id).status is ProposalStatus.FAILED  # type: ignore[union-attr]

    plan.fail_apply = None
    p2 = propose(svc)
    out = svc.decide(p2.id, schemas.DecideRequest(accept=True, edited_payload={"text": "no id"}))
    assert out.status is ProposalStatus.FAILED and "block_id" in (out.error or "")

    p3 = propose(svc)
    too_long = {**p3.payload, "text": "x" * 301}  # planner schema caps text at 300
    out = svc.decide(p3.id, schemas.DecideRequest(accept=True, edited_payload=too_long))
    assert out.status is ProposalStatus.FAILED and out.error is not None
    assert out.error.startswith("ValidationError")
    assert len(plan.calls) == 0


def test_decide_reject(db: Session, plan: type[FakePlanner]) -> None:
    svc = AgentsService(db)
    p = propose(svc)
    out = svc.decide(p.id, schemas.DecideRequest(accept=False))
    assert out.status is ProposalStatus.REJECTED and out.decided_at is not None
    assert out.applied_at is None and out.error is None and plan.calls == []
    assert [e.accepted for e in decided_events()] == [False]


def test_decide_accept_observation_has_nothing_to_apply(
    db: Session, fake_planner: type[FakePlanner]
) -> None:
    svc = AgentsService(db)
    p = propose(svc, block_id=None)
    assert p.kind is ProposalKind.OBSERVATION
    out = svc.decide(p.id, schemas.DecideRequest(accept=True))
    assert out.status is ProposalStatus.ACCEPTED and out.decided_at is not None
    assert out.applied_at is None and fake_planner.calls == []
    assert decided_events()[0].kind is ProposalKind.OBSERVATION


def test_decide_twice_is_a_state_error_and_unknown_is_not_found(
    db: Session, plan: type[FakePlanner]
) -> None:
    svc = AgentsService(db)
    p = propose(svc)
    svc.decide(p.id, schemas.DecideRequest(accept=False))
    with pytest.raises(ProposalStateError, match="already rejected"):
        svc.decide(p.id, schemas.DecideRequest(accept=True))
    with pytest.raises(ProposalNotFoundError, match="999"):
        svc.decide(999, schemas.DecideRequest(accept=True))
    assert len(decided_events()) == 1


# --- provider info ------------------------------------------------------------


def test_provider_info(db: Session) -> None:
    assert AgentsService(db).provider_info() == schemas.ProviderInfo(
        provider="none",
        model=None,
        available=False,
        detail="no LLM configured; agents use their rule-based path",
    )
    down = FakeProvider(available=False)
    assert AgentsService(db, provider=down).provider_info() == schemas.ProviderInfo(
        provider="fake", model="fake-1", available=False, detail="fake is down"
    )
    assert AgentsService(db, provider=FakeProvider()).provider_info().available is True

    class Crashy(FakeProvider):
        def available(self) -> bool:
            raise RuntimeError("socket exploded")

    info = AgentsService(db, provider=Crashy()).provider_info()
    assert info.available is False and info.detail == "socket exploded"
