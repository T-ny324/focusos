"""generate_draft end to end: through the service with every input module real, and over HTTP."""

from __future__ import annotations

import itertools
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.core.clock import day_key_for
from backend.core.types import (
    ApplicationStage,
    BlockKind,
    BlockStatus,
    ChessEntryKind,
    PlanSource,
    PlanStatus,
    PresetKind,
    QuestionKind,
    QuestionOutcome,
    SkipReason,
)
from backend.modules.applications.schemas import ApplicationCreate
from backend.modules.applications.service import ApplicationsService
from backend.modules.braingym.schemas import ChessEntryCreate
from backend.modules.braingym.service import BraingymService
from backend.modules.planner import schemas
from backend.modules.planner.service import BlockStateError, PlannerService
from backend.modules.planner.tests.conftest import DAY, FakeClock
from backend.modules.practice.schemas import QuestionCreate
from backend.modules.practice.service import PracticeService
from backend.modules.tracks.schemas import TrackCreate, TrackUpdate
from backend.modules.tracks.service import TracksService

GEN = "/api/planner/generate"


@pytest.fixture(autouse=True)
def at_nine(clock: FakeClock) -> None:
    """Today's draft starts from now; pin the clock to the window start (London == UTC today)."""
    clock.set(datetime(2026, 10, 26, 9, 0, tzinfo=UTC))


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
    result = svc.generate_draft(schemas.GenerateRequest(top3=["finish fpga UART"]))
    plan = result.plan
    assert result.unplaced_top3 == [] and result.dropped_minutes == 0
    assert plan.day_key == DAY
    assert plan.source == PlanSource.RULE and plan.status == PlanStatus.DRAFT
    assert plan.available_minutes == 480
    assert all(b.status == BlockStatus.PLANNED and b.place is None for b in plan.blocks)

    first = plan.blocks[0]
    assert first.kind == BlockKind.REVIEW and first.track_key == "probability"
    assert first.action == "Review 1 due probability question"
    assert first.planned_minutes == 10 and len(first.review_item_ids) == 1
    assert first.preset == PresetKind.POMODORO

    by_action = {b.action: b for b in plan.blocks}
    leetcode = by_action["1 leetcode question"]
    assert leetcode.planned_minutes == 25 and leetcode.kind == BlockKind.FOCUS
    assert "3 probability questions" not in by_action  # the review covers probability
    admin = next(b for b in plan.blocks if b.kind == BlockKind.ADMIN)
    assert admin.track_key == "applications" and admin.planned_minutes == 45
    assert admin.action == "Send 1 application · due: Acme (2026-10-29)"
    protected = next(b for b in plan.blocks if b.action == "Cube — protected brain-gym time")
    assert protected.preset == PresetKind.FREE and protected.planned_minutes == 20
    assert plan.blocks[-1].track_key == "cube"  # Tier 3 last
    assert any(b.action == "finish fpga UART" for b in plan.blocks)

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
    ).plan
    assert plan.available_minutes == 600
    assert plan.blocks[-1].end_time <= datetime(2026, 1, 1, 12).time()
    assert sum(b.planned_minutes for b in plan.blocks) <= 180


def test_generate_refuses_existing_plan_unless_replace(world: Session) -> None:
    svc = PlannerService(world)
    first = svc.generate_draft(schemas.GenerateRequest()).plan
    with pytest.raises(BlockStateError, match="rule-generated draft for 2026-10-26 already exists"):
        svc.generate_draft(schemas.GenerateRequest())
    again = svc.generate_draft(schemas.GenerateRequest(replace=True, available_minutes=120)).plan
    assert again.id == first.id and again.available_minutes == 120
    assert sum(b.planned_minutes for b in again.blocks) < sum(
        b.planned_minutes for b in first.blocks
    )
    assert {b.id for b in again.blocks}.isdisjoint({b.id for b in first.blocks})


def test_generate_never_touches_a_day_in_progress(world: Session) -> None:
    svc = PlannerService(world)
    plan = svc.generate_draft(schemas.GenerateRequest()).plan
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


def test_generate_with_zero_budget_gives_an_empty_plan(seeded: Session, clock: FakeClock) -> None:
    result = PlannerService(seeded).generate_draft(schemas.GenerateRequest(available_minutes=0))
    assert result.plan.source == PlanSource.RULE
    assert result.plan.blocks == []
    assert result.dropped_minutes > 0


def test_generate_refuses_a_manual_plan_with_its_own_message(world: Session) -> None:
    svc = PlannerService(world)
    svc.save_plan(
        schemas.PlanSave(
            day_key=DAY,
            blocks=[
                schemas.BlockIn(
                    start_time=datetime(2026, 1, 1, 9).time(),
                    end_time=datetime(2026, 1, 1, 10).time(),
                    track_key="probability",
                    action="my own plan",
                )
            ],
            source=PlanSource.MANUAL,
        )
    )
    with pytest.raises(BlockStateError, match="a manual plan for 2026-10-26 already exists"):
        svc.generate_draft(schemas.GenerateRequest())


def test_sent_application_with_a_past_deadline_forces_no_admin_block(
    world: Session, clock: FakeClock
) -> None:
    apps = ApplicationsService(world)
    for row in apps.list_applications():
        apps.delete(row.id)
    apps.create(
        ApplicationCreate(
            company="Done",
            role="Quant",
            deadline=date(2026, 10, 1),
            stage=ApplicationStage.APPLIED,
        )
    )  # applied today -> quota (1) met
    plan = PlannerService(world).generate_draft(schemas.GenerateRequest()).plan
    assert all(b.kind != BlockKind.ADMIN for b in plan.blocks)


def test_unsent_overdue_application_still_gets_an_admin_block(
    world: Session, clock: FakeClock
) -> None:
    ApplicationsService(world).create(
        ApplicationCreate(company="Late", role="Quant", deadline=date(2026, 10, 1))
    )
    plan = PlannerService(world).generate_draft(schemas.GenerateRequest()).plan
    admin = next(b for b in plan.blocks if b.kind == BlockKind.ADMIN)
    assert "Late (2026-10-01)" in admin.action


def test_unmatched_top3_is_returned_not_pinned(world: Session) -> None:
    result = PlannerService(world).generate_draft(
        schemas.GenerateRequest(top3=["fix my website", "finish fpga UART"])
    )
    assert result.unplaced_top3 == ["fix my website"]
    assert not any("website" in b.action for b in result.plan.blocks)


def test_deficit_done_counts_sessions_logs_and_braingym(
    world: Session, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("backend.modules.braingym.service.now_utc", clock)
    TracksService(world).create_track(
        TrackCreate(key="chess", name="Chess", tier=2, weekly_target_minutes=700)
    )
    svc = PlannerService(world)

    def chess_actions() -> list[str]:
        plan = svc.generate_draft(schemas.GenerateRequest(replace=True)).plan
        return [b.action for b in plan.blocks if b.track_key == "chess"]

    assert all("(0/700 min done)" in a for a in chess_actions())
    BraingymService(world).log_chess(ChessEntryCreate(kind=ChessEntryKind.STUDY, minutes=40))
    actions = chess_actions()
    assert actions and all("(40/700 min done)" in a for a in actions)


def test_todays_draft_starts_from_now_rounded_up(world: Session, clock: FakeClock) -> None:
    clock.set(datetime(2026, 10, 26, 15, 3, tzinfo=UTC))
    plan = PlannerService(world).generate_draft(schemas.GenerateRequest()).plan
    assert plan.blocks[0].start_time == datetime(2026, 1, 1, 15, 5).time()


def test_todays_draft_before_the_window_keeps_the_window_start(
    world: Session, clock: FakeClock
) -> None:
    clock.set(datetime(2026, 10, 26, 7, 30, tzinfo=UTC))
    plan = PlannerService(world).generate_draft(schemas.GenerateRequest()).plan
    assert plan.blocks[0].start_time == datetime(2026, 1, 1, 9, 0).time()


def test_todays_draft_after_the_window_closed_is_a_value_error(
    world: Session, clock: FakeClock
) -> None:
    clock.set(datetime(2026, 10, 26, 22, 50, tzinfo=UTC))  # 22:50 -> 22:50, only 10 min left
    with pytest.raises(ValueError, match="already closed"):
        PlannerService(world).generate_draft(schemas.GenerateRequest())


def test_other_days_ignore_the_clock(world: Session, clock: FakeClock) -> None:
    clock.set(datetime(2026, 10, 26, 15, 3, tzinfo=UTC))
    plan = PlannerService(world).generate_draft(schemas.GenerateRequest(day_key="2026-10-27")).plan
    assert plan.blocks[0].start_time == datetime(2026, 1, 1, 9, 0).time()


# --- HTTP ---------------------------------------------------------------------------


def test_generate_endpoint_status_codes(client: TestClient, clock: FakeClock) -> None:
    created = client.post(GEN, json={"top3": ["leetcode: two sum variants"]})
    assert created.status_code == 201, created.text
    result = created.json()
    body = result["plan"]
    assert body["source"] == "rule" and body["status"] == "draft" and body["blocks"]
    assert result["unplaced_top3"] == [] and result["dropped_minutes"] == 0
    assert any(b["action"] == "leetcode: two sum variants" for b in body["blocks"])
    assert client.post(GEN, json={"day_key": "2026-10-27", "top3": ["fix my website"]}).json()[
        "unplaced_top3"
    ] == ["fix my website"]

    assert client.post(GEN, json={}).status_code == 409
    replaced = client.post(GEN, json={"replace": True})
    assert replaced.status_code == 200 and replaced.json()["plan"]["id"] == body["id"]

    block_id = replaced.json()["plan"]["blocks"][0]["id"]
    assert client.post(f"/api/planner/blocks/{block_id}/start").status_code == 200
    started = client.post(GEN, json={"replace": True})
    assert started.status_code == 409 and "in progress" in started.json()["detail"]


def test_generate_endpoint_validation(client: TestClient, clock: FakeClock) -> None:
    bad = client.post(GEN, json={"window_start": "10:00", "window_end": "09:00"})
    assert bad.status_code == 422
    assert client.post(GEN, json={"day_key": "not-a-day"}).status_code == 422
    assert client.get("/api/planner/plan").json() is None
