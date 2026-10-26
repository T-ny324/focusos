"""Event handlers + worker: BlockSkipped / DayShutdown produce coach proposals; nothing raises."""

from __future__ import annotations

import json
import logging

import pytest
from sqlalchemy.orm import Session

from backend.core.domain_events import BlockSkipped, DayShutdown
from backend.core.events import bus
from backend.core.settings import reset_settings_cache
from backend.core.types import AgentName, BlockStatus, ProposalKind, SkipReason
from backend.modules.agents import events, schemas
from backend.modules.agents.service import AgentsService, register_events
from backend.modules.agents.tests.conftest import DAY, FakePlanner, make_block, make_plan
from backend.modules.agents.worker import AgentWorker, run_job


def skipped(
    reason: SkipReason = SkipReason.AVOIDED, note: str | None = "dreading it"
) -> BlockSkipped:
    return BlockSkipped(
        block_id=7,
        plan_id=1,
        track_key="fpga",
        reason=reason,
        note=note,
        planned_minutes=50,
        day_key=DAY,
    )


def test_register_events_subscribes_both_handlers_once() -> None:
    register_events(bus)
    register_events(bus)
    assert bus.handlers_for(BlockSkipped) == [events.on_block_skipped]
    assert bus.handlers_for(DayShutdown) == [events.on_day_shutdown]


def test_block_skipped_runs_coach_inline_in_test_env(
    db: Session, fake_planner: type[FakePlanner]
) -> None:
    fake_planner.plan = make_plan(
        [make_block(7, status=BlockStatus.SKIPPED, skip_reason=SkipReason.AVOIDED)]
    )
    register_events(bus)
    assert bus.publish(skipped(reason=SkipReason.TIRED, note="late")) == 1
    [run] = AgentsService(db).list_runs()
    assert run.agent is AgentName.COACH and run.proposal is not None
    assert run.proposal.kind is ProposalKind.NEXT_ACTION
    assert run.proposal.payload["block_id"] == 7
    assert run.proposal.payload["text"].startswith("Open fpga and do only the first 2 minutes")
    inputs = json.loads(run.inputs_summary)
    assert inputs["reason"] == "tired" and inputs["note"] == "late" and inputs["day_key"] == DAY


def test_day_shutdown_runs_observation_inline(db: Session, fake_planner: type[FakePlanner]) -> None:
    register_events(bus)
    bus.publish(DayShutdown(day_key=DAY, rating=3, lesson="start earlier", top3_tomorrow=()))
    [run] = AgentsService(db).list_runs()
    assert run.proposal is not None and run.proposal.kind is ProposalKind.OBSERVATION
    assert run.proposal.payload["facts"]["day_key"] == DAY
    assert json.loads(run.inputs_summary)["mode"] == "observation"


def test_failed_job_is_logged_and_never_raises(
    db: Session, fake_planner: type[FakePlanner], caplog: pytest.LogCaptureFixture
) -> None:
    register_events(bus)  # no plan → the coach raises AgentInputError inside the job
    with caplog.at_level(logging.ERROR):
        assert bus.publish(skipped()) == 1
    assert AgentsService(db).list_runs() == []
    assert "agent job coach failed" in caplog.text
    assert run_job(AgentName.PLANNER, schemas.AgentContext()) is None  # M4 agent → logged


def test_handlers_swallow_a_broken_worker(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    class Broken:
        def enqueue(self, agent: AgentName, ctx: schemas.AgentContext) -> None:
            raise RuntimeError("queue exploded")

    monkeypatch.setattr(events, "worker", Broken())
    with caplog.at_level(logging.ERROR):
        events.on_block_skipped(skipped())
        events.on_day_shutdown(DayShutdown(day_key=DAY, rating=1, lesson="x", top3_tomorrow=()))
    assert caplog.text.count("handler failed") == 2


def test_worker_thread_drains_the_queue_outside_the_test_env(
    db: Session, fake_planner: type[FakePlanner], monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_planner.plan = make_plan(
        [make_block(7, status=BlockStatus.SKIPPED, skip_reason=SkipReason.OTHER)]
    )
    monkeypatch.setenv("FOCUSOS_ENV", "dev")
    reset_settings_cache()
    worker = AgentWorker()
    ctx = schemas.AgentContext(day_key=DAY, block_id=7)
    worker.enqueue(AgentName.COACH, ctx)
    worker.enqueue(AgentName.COACH, ctx)
    worker.enqueue(AgentName.PLANNER, ctx)  # fails inside the job; the thread keeps going
    assert worker.wait_idle(timeout=10) and worker.pending() == 0
    assert len(AgentsService(db).list_runs()) == 2
