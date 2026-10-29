"""generate_draft end to end: through the service with every input module real, and over HTTP."""

from __future__ import annotations

import itertools
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.core.clock import day_key_for
from backend.core.types import (
    BlockKind,
    BlockStatus,
    PlanSource,
    PlanStatus,
    PresetKind,
    QuestionKind,
    QuestionOutcome,
    SkipReason,
)
from backend.modules.applications.schemas import ApplicationCreate
from backend.modules.applications.service import ApplicationsService
from backend.modules.planner import schemas
from backend.modules.planner.service import BlockStateError, PlannerService
from backend.modules.planner.tests.conftest import DAY, FakeClock
from backend.modules.practice.schemas import QuestionCreate
from backend.modules.practice.service import PracticeService
from backend.modules.tracks.schemas import TrackCreate, TrackUpdate
from backend.modules.tracks.service import TracksService

GEN = "/api/planner/generate"


@pytest.fixture
def world(seeded: Session, clock: FakeClock, monkeypatch: pytest.MonkeyPatch) -> Session:
    """`seeded` + an applications track, a Tier 3 track, one due probability review and an
    application with a deadline in three days."""
    monkeypatch.setattr(
        "backend.modules.applications.service.today_key", lambda: day_key_for(clock.now)
    )
    tracks = TracksService(seeded)
    tracks.create_track(
        TrackCreate(
            key="applications",
            name="Applications",
            tier=1,
            weight=0.5,
            weekly_target_minutes=180,
            default_preset=PresetKind.DEEPWORK,
        )
    )
    tracks.create_track(
        TrackCreate(
            key="cube",
            name="Cube",
            tier=3,
            weight=0.2,
            weekly_target_minutes=90,
            default_preset=PresetKind.FREE,
        )
    )
    for key, weight, target in (
        ("probability", 1.0, 360),
        ("leetcode", 1.0, 360),
        ("fpga", 0.5, 240),
    ):
        tracks.update_track(key, TrackUpdate(weight=weight, weekly_target_minutes=target))
    PracticeService(seeded).log_question(
        QuestionCreate(
            kind=QuestionKind.PROBABILITY,
            source="Green book",
            outcome=QuestionOutcome.FAILED,
            logged_at=datetime(2026, 10, 25, 12, 0, tzinfo=UTC),  # due the next day = DAY
        )
    )
    ApplicationsService(seeded).create(
        ApplicationCreate(company="Acme", role="Quant", deadline=date(2026, 10, 29))
    )
    return seeded


def test_generate_draft_builds_the_day(world: Session, clock: FakeClock) -> None:
    svc = PlannerService(world)
    plan = svc.generate_draft(schemas.GenerateRequest(top3=["finish fpga UART"]))
    assert plan.day_key == DAY
    assert plan.source == PlanSource.RULE and plan.status == PlanStatus.DRAFT
    assert plan.available_minutes == 480
    assert all(b.status == BlockStatus.PLANNED and b.place is None for b in plan.blocks)

    first = plan.blocks[0]
    assert first.kind == BlockKind.REVIEW and first.track_key == "probability"
    assert first.action == "Review 1 due probability questions"
    assert first.planned_minutes == 10 and len(first.review_item_ids) == 1
    assert first.preset == PresetKind.POMODORO

    by_action = {b.action: b for b in plan.blocks}
    leetcode = by_action["1 leetcode questions"]
    assert leetcode.planned_minutes == 25 and leetcode.kind == BlockKind.FOCUS
    assert "3 probability questions" not in by_action  # the review covers probability
    admin = next(b for b in plan.blocks if b.kind == BlockKind.ADMIN)
    assert admin.track_key == "applications" and admin.planned_minutes == 45
    assert admin.action == "Send 1 applications · due: Acme (2026-10-29)"
    protected = next(b for b in plan.blocks if b.action == "Cube — protected brain-gym time")
    assert protected.preset == PresetKind.FREE and protected.planned_minutes == 20
    assert plan.blocks[-1].track_key == "cube"  # Tier 3 last
    assert any(b.action == "FPGA: finish fpga UART" for b in plan.blocks)

    focus_minutes = sum(b.planned_minutes for b in plan.blocks)
    assert focus_minutes <= 480
    times = [(b.start_time, b.end_time) for b in plan.blocks]
    assert times == sorted(times)
    assert all(a_end <= b_start for (_, a_end), (b_start, _) in itertools.pairwise(times))
    assert plan.blocks[0].start_time.hour == 9 and plan.blocks[-1].end_time.hour <= 23
    assert svc.get_plan(DAY) == plan


def test_generate_respects_budget_and_window(world: Session) -> None:
    svc = PlannerService(world)
    plan = svc.generate_draft(
        schemas.GenerateRequest(
            available_minutes=600,
            window_start=datetime(2026, 1, 1, 9).time(),
            window_end=datetime(2026, 1, 1, 12).time(),
        )
    )
    assert plan.available_minutes == 600
    assert plan.blocks[-1].end_time <= datetime(2026, 1, 1, 12).time()
    assert sum(b.planned_minutes for b in plan.blocks) <= 180


def test_generate_refuses_existing_plan_unless_replace(world: Session) -> None:
    svc = PlannerService(world)
    first = svc.generate_draft(schemas.GenerateRequest())
    with pytest.raises(BlockStateError):
        svc.generate_draft(schemas.GenerateRequest())
    again = svc.generate_draft(schemas.GenerateRequest(replace=True, available_minutes=120))
    assert again.id == first.id and again.available_minutes == 120
    assert sum(b.planned_minutes for b in again.blocks) < sum(
        b.planned_minutes for b in first.blocks
    )
    assert {b.id for b in again.blocks}.isdisjoint({b.id for b in first.blocks})


def test_generate_never_touches_a_day_in_progress(world: Session) -> None:
    svc = PlannerService(world)
    plan = svc.generate_draft(schemas.GenerateRequest())
    svc.skip_block(plan.blocks[0].id, schemas.SkipRequest(reason=SkipReason.TIRED))
    with pytest.raises(BlockStateError, match="in progress"):
        svc.generate_draft(schemas.GenerateRequest(replace=True))


def test_generate_rejects_a_bad_window(world: Session) -> None:
    svc = PlannerService(world)
    with pytest.raises(ValueError, match="window_end"):
        svc.generate_draft(
            schemas.GenerateRequest(
                window_start=datetime(2026, 1, 1, 12).time(),
                window_end=datetime(2026, 1, 1, 12).time(),
            )
        )
    assert svc.get_plan(DAY) is None


def test_generate_with_zero_budget_keeps_only_the_fixed_blocks(
    seeded: Session, clock: FakeClock
) -> None:
    plan = PlannerService(seeded).generate_draft(schemas.GenerateRequest(available_minutes=0))
    assert plan.source == PlanSource.RULE
    assert [b.action for b in plan.blocks] == [
        "3 probability questions",
        "1 leetcode questions",
    ]


# --- HTTP ---------------------------------------------------------------------------


def test_generate_endpoint_status_codes(client: TestClient, clock: FakeClock) -> None:
    created = client.post(GEN, json={"top3": ["leetcode: two sum variants"]})
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["source"] == "rule" and body["status"] == "draft" and body["blocks"]
    assert any(
        b["action"].startswith("LeetCode / DSA (C++): leetcode: two") for b in body["blocks"]
    )

    assert client.post(GEN, json={}).status_code == 409
    replaced = client.post(GEN, json={"replace": True})
    assert replaced.status_code == 200 and replaced.json()["id"] == body["id"]

    block_id = replaced.json()["blocks"][0]["id"]
    assert client.post(f"/api/planner/blocks/{block_id}/start").status_code == 200
    started = client.post(GEN, json={"replace": True})
    assert started.status_code == 409 and "in progress" in started.json()["detail"]


def test_generate_endpoint_validation(client: TestClient, clock: FakeClock) -> None:
    bad = client.post(GEN, json={"window_start": "10:00", "window_end": "09:00"})
    assert bad.status_code == 422
    assert client.post(GEN, json={"day_key": "not-a-day"}).status_code == 422
    assert client.get("/api/planner/plan").json() is None
