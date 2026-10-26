"""Service rules on a bare DB session: upsert semantics, ordering, next block, start/skip/smallest
action, the SessionCompleted handler, minimum viable day and completion stats."""

from __future__ import annotations

from datetime import UTC, datetime, time

import pytest
from sqlalchemy.orm import Session

from backend.core.domain_events import (
    BlockCompleted,
    BlockSkipped,
    BlockStarted,
    PlanCreated,
    SessionCompleted,
)
from backend.core.events import DomainEvent, bus
from backend.core.prefs import PrefsService
from backend.core.types import (
    BlockKind,
    BlockStatus,
    PlanSource,
    PlanStatus,
    PresetKind,
    QuestionKind,
    QuestionOutcome,
    SessionOutcome,
    SkipReason,
)
from backend.modules.habits.service import HabitsService
from backend.modules.planner import schemas
from backend.modules.planner.models import PlanBlock
from backend.modules.planner.service import (
    BlockNotFoundError,
    BlockStateError,
    PlannerService,
    implementation_intention,
    on_session_completed,
    register_events,
)
from backend.modules.planner.tests.conftest import DAY, MONDAY_10, FakeClock, block, save
from backend.modules.practice.schemas import QuestionCreate
from backend.modules.practice.service import PracticeService
from backend.modules.sessions.schemas import SessionFinish, SessionStart
from backend.modules.sessions.service import SessionConflictError, SessionsService
from backend.modules.tracks.service import TrackNotFoundError


def _events[E: DomainEvent](kind: type[E]) -> list[E]:
    return [e for e in bus.published if isinstance(e, kind)]


def _sid(out: schemas.BlockOut) -> int:
    assert out.session_id is not None
    return out.session_id


def _force(
    db: Session,
    block_id: int,
    status: BlockStatus,
    *,
    actual: int | None = None,
    session_id: int | None = None,
) -> None:
    """Put a block into a state directly (what the SessionCompleted handler would do)."""
    row = db.get(PlanBlock, block_id)
    assert row is not None
    row.status = status
    row.actual_minutes = actual
    row.session_id = session_id
    db.commit()


def _finish(db: Session, session_id: int, outcome: SessionOutcome = SessionOutcome.DONE) -> None:
    SessionsService(db).finish(session_id, SessionFinish(focus_rating=4, outcome=outcome))


# --- save_plan ---------------------------------------------------------------------------


def test_save_creates_plan_with_defaults_ordered_by_start_time(svc: PlannerService) -> None:
    out = save(
        svc,
        block("11:00", "12:30", "fpga"),
        block("09:00", "10:30"),
        block("10:30", "11:00", "leetcode", place="desk"),
    )
    assert out.day_key == DAY
    assert out.status == PlanStatus.DRAFT and out.source == PlanSource.MANUAL
    assert out.available_minutes == 480  # Monday budget from prefs
    assert [b.start_time for b in out.blocks] == [time(9), time(10, 30), time(11)]
    assert [b.order for b in out.blocks] == [0, 1, 2]
    assert [b.planned_minutes for b in out.blocks] == [90, 30, 90]
    assert [b.track_key for b in out.blocks] == ["probability", "leetcode", "fpga"]
    assert out.planned_minutes == 210
    assert all(b.status == BlockStatus.PLANNED and b.session_id is None for b in out.blocks)
    assert all(b.plan_id == out.id for b in out.blocks)
    assert out.blocks[1].place == "desk" and out.blocks[0].kind == BlockKind.FOCUS
    events = _events(PlanCreated)
    assert len(events) == 1
    event = events[0]
    assert (event.plan_id, event.day_key, event.source) == (out.id, DAY, "manual")
    assert (event.blocks, event.planned_minutes) == (3, 210)
    assert svc.get_plan() == out


def test_save_budget_follows_weekday_unless_given(svc: PlannerService) -> None:
    saturday = save(svc, block("09:00", "10:00"), day_key="2026-10-31")
    assert saturday.available_minutes == 240
    explicit = save(svc, block("09:00", "10:00"), day_key="2026-10-30", available_minutes=120)
    assert explicit.available_minutes == 120
    assert explicit.day_key == "2026-10-30"
    assert svc.get_plan("2026-10-31") is not None and svc.get_plan("2026-10-30") is not None
    assert len(_events(PlanCreated)) == 2


def test_save_updates_blocks_in_place_and_preserves_progress(
    svc: PlannerService, seeded: Session
) -> None:
    first = save(svc, block("09:00", "10:00"), block("10:00", "11:00", "leetcode"))
    a, b = first.blocks
    _force(seeded, a.id, BlockStatus.DONE, actual=45, session_id=7)
    svc.skip_block(b.id, schemas.SkipRequest(reason=SkipReason.TIRED, note="late night"))
    bus.published.clear()

    second = save(
        svc,
        {**block("09:30", "10:15"), "id": a.id, "action": "edited", "place": "library"},
        {**block("10:00", "11:00", "fpga"), "id": b.id},
        source=PlanSource.AGENT,
    )
    assert second.id == first.id and second.source == PlanSource.AGENT
    assert second.available_minutes == 480  # kept when not given
    assert [x.id for x in second.blocks] == [a.id, b.id]
    edited = second.blocks[0]
    assert (edited.action, edited.place, edited.start_time) == ("edited", "library", time(9, 30))
    assert edited.planned_minutes == 45
    assert (edited.status, edited.actual_minutes, edited.session_id) == (BlockStatus.DONE, 45, 7)
    kept = second.blocks[1]
    assert kept.track_key == "fpga"
    assert (kept.status, kept.skip_reason, kept.skip_note) == (
        BlockStatus.SKIPPED,
        SkipReason.TIRED,
        "late night",
    )
    assert second.status == PlanStatus.CLOSED  # every block is terminal
    assert _events(PlanCreated) == []  # an update publishes nothing


def test_save_drops_missing_planned_but_keeps_skipped_and_progress(
    svc: PlannerService, seeded: Session
) -> None:
    plan = save(
        svc,
        block("09:00", "10:00"),
        block("10:00", "11:00"),
        block("11:00", "12:00"),
        block("12:00", "13:00"),
        block("13:00", "14:00"),
    )
    ids = [b.id for b in plan.blocks]
    svc.skip_block(ids[1], schemas.SkipRequest(reason=SkipReason.AVOIDED))
    _force(seeded, ids[2], BlockStatus.DONE, actual=55)
    _force(seeded, ids[3], BlockStatus.ACTIVE, session_id=3)
    _force(seeded, ids[4], BlockStatus.PARTIAL, actual=20)

    out = save(svc, block("15:00", "16:00"))  # mentions none of the existing blocks
    statuses = {b.id: b.status for b in out.blocks}
    assert ids[0] not in statuses  # untouched planned block: dropped
    assert statuses[ids[1]] == BlockStatus.SKIPPED  # a skip is evidence: kept
    assert statuses[ids[2]] == BlockStatus.DONE
    assert statuses[ids[3]] == BlockStatus.ACTIVE
    assert statuses[ids[4]] == BlockStatus.PARTIAL
    assert [b.start_time for b in out.blocks] == [
        time(10),
        time(11),
        time(12),
        time(13),
        time(15),
    ]
    assert [b.order for b in out.blocks] == [0, 1, 2, 3, 4]
    assert out.blocks[4].status == BlockStatus.PLANNED
    assert out.status == PlanStatus.ACTIVE
    assert seeded.get(PlanBlock, ids[0]) is None
    assert seeded.get(PlanBlock, ids[1]) is not None  # skipped rows survive the editor


def test_save_empty_payload_clears_planned_blocks(svc: PlannerService) -> None:
    plan = save(svc, block("09:00", "10:00"))
    out = save(svc)
    assert out.id == plan.id and out.blocks == [] and out.planned_minutes == 0
    assert out.status == PlanStatus.DRAFT


def test_save_rejects_end_not_after_start(svc: PlannerService) -> None:
    with pytest.raises(ValueError, match="after start_time"):
        save(svc, block("10:00", "10:00"))
    with pytest.raises(ValueError, match="after start_time"):
        save(svc, block("10:00", "09:00"))
    with pytest.raises(ValueError, match="one minute"):
        save(svc, block("10:00:00", "10:00:30"))
    assert svc.get_plan() is None
    assert _events(PlanCreated) == []


def test_save_rejects_unknown_track(svc: PlannerService) -> None:
    with pytest.raises(TrackNotFoundError):
        save(svc, block("09:00", "10:00"), block("10:00", "11:00", "nope"))
    assert svc.get_plan() is None


def test_save_rejects_block_id_outside_the_plan(svc: PlannerService) -> None:
    other = save(svc, block("09:00", "10:00"), day_key="2026-10-27")
    with pytest.raises(BlockNotFoundError):
        save(svc, {**block("09:00", "10:00"), "id": other.blocks[0].id})
    with pytest.raises(BlockNotFoundError):
        save(svc, {**block("09:00", "10:00"), "id": 999}, day_key="2026-10-27")
    assert svc.get_plan() is None
    assert svc.get_plan("2026-10-27") == other


def test_day_key_validation(svc: PlannerService) -> None:
    with pytest.raises(ValueError):
        save(svc, block("09:00", "10:00"), day_key="2026-13-45")
    with pytest.raises(ValueError):
        svc.get_plan("yesterday")
    with pytest.raises(ValueError):
        svc.next_block("2026-02-30")
    with pytest.raises(ValueError):
        svc.mvd_status("2026-1-5x")
    assert svc.get_plan() is None and svc.get_plan("2026-10-27") is None


# --- implementation intention --------------------------------------------------------------


def test_implementation_intention_on_blocks(svc: PlannerService) -> None:
    out = save(
        svc,
        block("09:00", "10:00", action="finish Q1–Q5 of probability set 3", place="my desk"),
        block("14:05", "15:00", "fpga", action="review the FIFO testbench"),
    )
    assert (
        out.blocks[0].implementation_intention
        == "At 09:00 I will finish Q1–Q5 of probability set 3 at my desk"
    )
    assert out.blocks[1].implementation_intention == "At 14:05 I will review the FIFO testbench"


@pytest.mark.parametrize(
    ("start", "action", "place", "expected"),
    [
        (time(9), "x", None, "At 09:00 I will x"),
        (time(23, 7), "x", "", "At 23:07 I will x"),
        (time(0, 30), "sleep", "bed", "At 00:30 I will sleep at bed"),
    ],
)
def test_implementation_intention_function(
    start: time, action: str, place: str | None, expected: str
) -> None:
    assert implementation_intention(start, action, place) == expected


# --- next_block ------------------------------------------------------------------------------


def test_next_block_none_without_plan_or_planned_blocks(svc: PlannerService) -> None:
    empty = schemas.NextBlock(block=None, starts_in_minutes=None, is_overdue=False)
    assert svc.next_block() == empty
    plan = save(svc, block("09:00", "10:00"))
    svc.skip_block(plan.blocks[0].id, schemas.SkipRequest(reason=SkipReason.TIRED))
    assert svc.next_block() == empty
    assert svc.next_block("2026-10-27") == empty


def test_next_block_first_planned_with_minutes_until_start(
    svc: PlannerService, clock: FakeClock
) -> None:
    plan = save(svc, block("09:00", "09:30"), block("10:30", "11:00"), block("12:00", "13:00"))
    nb = svc.next_block()
    assert nb.block is not None and nb.block.id == plan.blocks[0].id
    assert nb.starts_in_minutes == -60 and nb.is_overdue

    svc.skip_block(plan.blocks[0].id, schemas.SkipRequest(reason=SkipReason.AVOIDED))
    nb = svc.next_block()
    assert nb.block is not None and nb.block.id == plan.blocks[1].id
    assert nb.starts_in_minutes == 30 and not nb.is_overdue

    clock.set(MONDAY_10.replace(hour=10, minute=30))
    nb = svc.next_block()
    assert nb.starts_in_minutes == 0 and not nb.is_overdue
    clock.set(MONDAY_10.replace(hour=10, minute=30, second=30))
    nb = svc.next_block()
    assert nb.starts_in_minutes == -1 and nb.is_overdue  # any lateness counts


def test_next_block_after_midnight_belongs_to_the_same_logical_day(
    svc: PlannerService, clock: FakeClock
) -> None:
    clock.set(datetime(2026, 10, 26, 23, 0, tzinfo=UTC))
    plan = save(svc, block("01:00", "02:00"))
    assert plan.day_key == DAY
    nb = svc.next_block()
    assert nb.starts_in_minutes == 120 and not nb.is_overdue
    clock.set(datetime(2026, 10, 27, 1, 30, tzinfo=UTC))  # still logical 2026-10-26
    nb = svc.next_block()
    assert nb.block is not None and nb.block.id == plan.blocks[0].id
    assert nb.starts_in_minutes == -30 and nb.is_overdue


# --- start_block ---------------------------------------------------------------------------


def test_start_block_starts_a_real_session(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    plan = save(svc, block("10:00", "11:30", place="desk"), block("12:00", "13:00", "fpga"))
    first = plan.blocks[0]
    out = svc.start_block(first.id)
    assert out.id == first.id and out.status == BlockStatus.ACTIVE
    current = SessionsService(seeded).current()
    assert current is not None and current.id == _sid(out)
    assert current.track_key == "probability" and current.intention == first.action
    assert current.plan_block_id == first.id and current.planned_minutes == 90
    assert current.preset.kind == PresetKind.POMODORO  # the track's default preset
    assert current.started_at == MONDAY_10 and current.day_key == DAY
    after = svc.get_plan()
    assert after is not None and after.status == PlanStatus.ACTIVE
    assert after.blocks[1].status == BlockStatus.PLANNED
    events = _events(BlockStarted)
    assert len(events) == 1
    event = events[0]
    assert (event.block_id, event.plan_id, event.track_key) == (first.id, plan.id, "probability")
    assert (event.session_id, event.day_key) == (_sid(out), DAY)


def test_start_block_prefers_the_block_preset(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    plan = save(svc, block("10:00", "11:00", preset="deepwork"))
    out = svc.start_block(plan.blocks[0].id)
    assert SessionsService(seeded).get(_sid(out)).preset.kind == PresetKind.DEEPWORK


def test_start_block_conflicts_when_a_session_is_open(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    plan = save(svc, block("10:00", "11:00"), block("11:00", "12:00"))
    first = svc.start_block(plan.blocks[0].id)
    with pytest.raises(SessionConflictError) as excinfo:
        svc.start_block(plan.blocks[1].id)
    assert excinfo.value.current_id == _sid(first)
    after = svc.get_plan()
    assert after is not None
    assert after.blocks[1].status == BlockStatus.PLANNED and after.blocks[1].session_id is None
    assert len(_events(BlockStarted)) == 1


def test_start_block_requires_a_planned_block(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    plan = save(svc, block("10:00", "11:00"))
    block_id = plan.blocks[0].id
    svc.skip_block(block_id, schemas.SkipRequest(reason=SkipReason.OTHER))
    with pytest.raises(BlockStateError, match="skipped"):
        svc.start_block(block_id)
    with pytest.raises(BlockNotFoundError):
        svc.start_block(999)
    assert SessionsService(seeded).current() is None


# --- skip_block ----------------------------------------------------------------------------


def test_skip_sets_reason_and_note_and_publishes(svc: PlannerService) -> None:
    plan = save(svc, block("10:00", "11:00"))
    out = svc.skip_block(
        plan.blocks[0].id, schemas.SkipRequest(reason=SkipReason.UNCLEAR, note="which set?")
    )
    assert out.status == BlockStatus.SKIPPED
    assert (out.skip_reason, out.skip_note) == (SkipReason.UNCLEAR, "which set?")
    events = _events(BlockSkipped)
    assert len(events) == 1
    event = events[0]
    assert (event.block_id, event.plan_id, event.track_key) == (out.id, plan.id, "probability")
    assert (event.reason, event.note, event.planned_minutes, event.day_key) == (
        SkipReason.UNCLEAR,
        "which set?",
        60,
        DAY,
    )
    after = svc.get_plan()
    assert after is not None and after.status == PlanStatus.CLOSED


def test_skip_rejects_active_and_already_skipped_blocks(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    plan = save(svc, block("10:00", "11:00"), block("11:00", "12:00"))
    a, b = plan.blocks
    svc.start_block(a.id)
    with pytest.raises(BlockStateError, match="finish"):
        svc.skip_block(a.id, schemas.SkipRequest(reason=SkipReason.TIRED))
    svc.skip_block(b.id, schemas.SkipRequest(reason=SkipReason.TIRED))
    with pytest.raises(BlockStateError, match="skipped"):
        svc.skip_block(b.id, schemas.SkipRequest(reason=SkipReason.TIRED))
    with pytest.raises(BlockNotFoundError):
        svc.skip_block(999, schemas.SkipRequest(reason=SkipReason.TIRED))
    assert len(_events(BlockSkipped)) == 1


# --- smallest_next_action ------------------------------------------------------------------


def test_smallest_next_action_inserts_before_the_stuck_block(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    plan = save(
        svc,
        block("09:00", "09:30", "fpga"),
        block("10:30", "12:00", place="desk"),
        block("12:00", "13:00"),
    )
    stuck = plan.blocks[1]
    clock.set(MONDAY_10.replace(hour=10, minute=41, second=20))
    new = svc.smallest_next_action(
        stuck.id,
        schemas.SmallestNextAction(
            text="open the notebook and solve Q1", minutes=5, start_now=False
        ),
    )
    assert new.id != stuck.id and new.plan_id == plan.id
    assert (new.start_time, new.end_time, new.planned_minutes) == (time(10, 41), time(10, 46), 5)
    assert (new.track_key, new.place, new.kind) == ("probability", "desk", BlockKind.FOCUS)
    assert new.preset == PresetKind.FREE
    assert new.status == BlockStatus.PLANNED and new.session_id is None
    assert new.implementation_intention == "At 10:41 I will open the notebook and solve Q1 at desk"
    after = svc.get_plan()
    assert after is not None
    assert [b.id for b in after.blocks] == [plan.blocks[0].id, new.id, stuck.id, plan.blocks[2].id]
    assert [b.order for b in after.blocks] == [0, 1, 2, 3]
    still = after.blocks[2]
    assert still.status == BlockStatus.PLANNED and still.action == stuck.action
    svc.skip_block(plan.blocks[0].id, schemas.SkipRequest(reason=SkipReason.INTERRUPTED))
    nb = svc.next_block()
    assert nb.block is not None and nb.block.id == new.id  # ahead of the stuck block
    assert nb.starts_in_minutes == -1 and nb.is_overdue  # started 10:41:00, now 10:41:20
    assert SessionsService(seeded).current() is None
    assert _events(BlockStarted) == []


def test_smallest_next_action_start_now_opens_a_session(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    plan = save(svc, block("10:30", "12:00"))
    new = svc.smallest_next_action(
        plan.blocks[0].id, schemas.SmallestNextAction(text="2-minute version")
    )
    assert new.status == BlockStatus.ACTIVE
    current = SessionsService(seeded).current()
    assert current is not None and current.id == _sid(new)
    assert current.intention == "2-minute version" and current.plan_block_id == new.id
    assert current.planned_minutes == 5 and current.preset.kind == PresetKind.FREE
    assert _events(BlockStarted)[0].block_id == new.id
    after = svc.get_plan()
    assert after is not None and after.status == PlanStatus.ACTIVE
    assert [b.status for b in after.blocks] == [BlockStatus.ACTIVE, BlockStatus.PLANNED]


def test_smallest_next_action_rolls_back_when_a_session_is_open(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    plan = save(svc, block("10:30", "12:00"), block("12:00", "13:00"))
    svc.start_block(plan.blocks[0].id)
    with pytest.raises(SessionConflictError):
        svc.smallest_next_action(plan.blocks[1].id, schemas.SmallestNextAction(text="tiny"))
    after = svc.get_plan()
    assert after is not None and len(after.blocks) == 2
    assert [b.order for b in after.blocks] == [0, 1]
    with pytest.raises(BlockNotFoundError):
        svc.smallest_next_action(999, schemas.SmallestNextAction(text="x"))


# --- SessionCompleted handler ----------------------------------------------------------------


def test_session_completed_marks_block_done_and_publishes(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    register_events(bus)
    plan = save(svc, block("10:00", "11:00"), block("11:00", "12:00"))
    started = svc.start_block(plan.blocks[0].id)
    clock.advance(minutes=48)
    _finish(seeded, _sid(started))
    seeded.expire_all()
    after = svc.get_plan()
    assert after is not None
    done = after.blocks[0]
    assert done.status == BlockStatus.DONE and done.actual_minutes == 48
    assert done.session_id == _sid(started)
    assert after.status == PlanStatus.ACTIVE  # the second block is still planned
    events = _events(BlockCompleted)
    assert len(events) == 1
    event = events[0]
    assert (event.block_id, event.plan_id, event.track_key) == (done.id, plan.id, "probability")
    assert (event.planned_minutes, event.actual_minutes, event.partial) == (60, 48, False)
    assert event.day_key == DAY


def test_session_completed_partial_earns_half_and_abandoned_goes_back_to_planned(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    register_events(bus)
    plan = save(svc, block("10:00", "11:00"), block("11:00", "12:00"))
    first = svc.start_block(plan.blocks[0].id)
    clock.advance(minutes=10)
    _finish(seeded, _sid(first), SessionOutcome.PARTIAL)
    second = svc.start_block(plan.blocks[1].id)
    clock.advance(minutes=3)
    _finish(seeded, _sid(second), SessionOutcome.ABANDONED)
    seeded.expire_all()
    after = svc.get_plan()
    assert after is not None
    # abandoned = no credit: the block is planned again (redo it, or skip it with a reason)
    assert [b.status for b in after.blocks] == [BlockStatus.PARTIAL, BlockStatus.PLANNED]
    assert [b.actual_minutes for b in after.blocks] == [10, None]
    assert after.blocks[1].session_id is None
    assert after.status == PlanStatus.ACTIVE
    assert [e.partial for e in _events(BlockCompleted)] == [True]
    assert svc.completion_stats(after.day_key, after.day_key).completion_rate == 0.25


def test_session_completed_ignores_unlinked_and_inactive_blocks(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    register_events(bus)
    plan = save(svc, block("10:00", "11:00"))
    block_id = plan.blocks[0].id
    sessions = SessionsService(seeded)
    unlinked = sessions.start(SessionStart(track_key="fpga", intention="free run"))
    _finish(seeded, unlinked.id)
    linked_but_planned = sessions.start(
        SessionStart(track_key="fpga", intention="manual", plan_block_id=block_id)
    )
    _finish(seeded, linked_but_planned.id)
    seeded.expire_all()
    after = svc.get_plan()
    assert after is not None
    assert after.blocks[0].status == BlockStatus.PLANNED and after.blocks[0].actual_minutes is None
    assert _events(BlockCompleted) == []


def test_session_completed_handler_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom() -> None:
        raise RuntimeError("database away")

    monkeypatch.setattr("backend.modules.planner.service.session_factory", boom)
    event = SessionCompleted(
        session_id=1,
        track_key="probability",
        day_key=DAY,
        plan_block_id=1,
        planned_minutes=25,
        actual_minutes=25,
        focus_rating=4,
        outcome=SessionOutcome.DONE,
        interruptions=0,
        distractions=0,
    )
    on_session_completed(event)  # logged, not raised
    assert _events(BlockCompleted) == []


# --- mvd_status ----------------------------------------------------------------------------


def test_mvd_status_reads_prefs_practice_and_habits(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    status = svc.mvd_status()
    assert status.day_key == DAY and not status.met
    assert [r.label for r in status.requirements] == [
        "3 probability questions",
        "1 leetcode question",
        "all habits checked",
    ]
    assert [(r.target, r.actual, r.met) for r in status.requirements] == [
        (3, 0, False),
        (1, 0, False),
        (2, 0, False),
    ]

    practice = PracticeService(seeded)
    for _ in range(3):
        practice.log_question(
            QuestionCreate(
                kind=QuestionKind.PROBABILITY,
                source="Green book",
                outcome=QuestionOutcome.SOLVED,
                logged_at=MONDAY_10,
            )
        )
    practice.log_question(
        QuestionCreate(
            kind=QuestionKind.LEETCODE,
            source="LeetCode",
            outcome=QuestionOutcome.FAILED,
            logged_at=MONDAY_10,
        )
    )
    habits = HabitsService(seeded)
    for habit in habits.list_habits():
        habits.check(habit.id, DAY)
    status = svc.mvd_status()
    assert status.met
    assert [(r.actual, r.met) for r in status.requirements] == [(3, True), (1, True), (2, True)]
    assert not svc.mvd_status("2026-10-27").met


def test_mvd_focus_minutes_and_habits_all_false(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    PrefsService(seeded).set(
        "minimum_viable_day",
        {"questions": {"probability": 1}, "habits_all": False, "focus_minutes": 30},
    )
    status = svc.mvd_status()
    assert [r.label for r in status.requirements] == ["1 probability question", "30 focus minutes"]
    assert status.requirements[1].actual == 0 and not status.met

    sessions = SessionsService(seeded)
    started = sessions.start(SessionStart(track_key="probability", intention="go"))
    clock.advance(minutes=45)
    _finish(seeded, started.id)
    status = svc.mvd_status()
    assert status.requirements[1] == schemas.MvdRequirement(
        label="30 focus minutes", target=30, actual=45, met=True
    )
    assert not status.met  # the question is still missing


def test_mvd_defaults_and_misconfigured_prefs(svc: PlannerService, seeded: Session) -> None:
    prefs = PrefsService(seeded)
    prefs.delete("minimum_viable_day")
    assert [r.label for r in svc.mvd_status().requirements] == [
        "3 probability questions",
        "1 leetcode question",
        "all habits checked",
    ]
    prefs.set(
        "minimum_viable_day", {"questions": {"leetcod": 1, "probability": 0}, "habits_all": 0}
    )
    status = svc.mvd_status()
    assert [(r.label, r.actual, r.met) for r in status.requirements] == [
        ("1 leetcod question", 0, False)
    ]
    prefs.set("minimum_viable_day", "nonsense")
    assert len(svc.mvd_status().requirements) == 3
    prefs.set("minimum_viable_day", {"questions": {}, "habits_all": False})
    empty = svc.mvd_status()
    assert empty.requirements == [] and empty.met


# --- completion_stats ------------------------------------------------------------------------


def test_completion_stats_maths(svc: PlannerService, seeded: Session) -> None:
    plan = save(
        svc,
        block("09:00", "10:00"),
        block("10:00", "11:00"),
        block("11:00", "12:00"),
        block("12:00", "13:00"),
        block("13:00", "14:00"),
        block("14:00", "15:00"),
    )
    ids = [b.id for b in plan.blocks]
    _force(seeded, ids[0], BlockStatus.DONE, actual=50)
    _force(seeded, ids[1], BlockStatus.DONE, actual=70)
    _force(seeded, ids[2], BlockStatus.PARTIAL, actual=20)
    svc.skip_block(ids[3], schemas.SkipRequest(reason=SkipReason.TIRED))
    svc.skip_block(ids[4], schemas.SkipRequest(reason=SkipReason.AVOIDED))
    svc.skip_block(ids[5], schemas.SkipRequest(reason=SkipReason.TIRED))
    save(svc, block("09:00", "10:30"), day_key="2026-10-20")  # in range, still planned
    save(svc, block("09:00", "10:00"), day_key="2026-10-19")  # out of range

    stats = svc.completion_stats("2026-10-20", DAY)
    assert (stats.start, stats.end) == ("2026-10-20", DAY)
    assert (stats.planned, stats.done, stats.partial, stats.skipped) == (7, 2, 1, 3)
    assert stats.completion_rate == round(2.5 / 7, 4)
    assert (stats.planned_minutes, stats.actual_minutes) == (450, 140)
    assert stats.top_skip_reasons == [(SkipReason.TIRED, 2), (SkipReason.AVOIDED, 1)]

    empty = svc.completion_stats("2026-01-01", "2026-01-31")
    assert (empty.planned, empty.done, empty.partial, empty.skipped) == (0, 0, 0, 0)
    assert empty.completion_rate == 0.0 and empty.top_skip_reasons == []
    assert (empty.planned_minutes, empty.actual_minutes) == (0, 0)

    with pytest.raises(ValueError, match="start must not be after end"):
        svc.completion_stats(DAY, "2026-10-20")
    with pytest.raises(ValueError):
        svc.completion_stats("bad", DAY)


# --- M2 ------------------------------------------------------------------------------------


def test_generate_draft_is_m2(svc: PlannerService) -> None:
    with pytest.raises(NotImplementedError, match="M2"):
        svc.generate_draft(schemas.GenerateRequest())


# --- review fixes (M1) ---------------------------------------------------------------------


def test_blocks_before_the_rollover_hour_come_last_and_may_cross_midnight(
    svc: PlannerService,
) -> None:
    plan = save(svc, block("01:30", "02:00"), block("23:30", "01:00"), block("09:00", "10:00"))
    assert [b.start_time for b in plan.blocks] == [time(9), time(23, 30), time(1, 30)]
    assert [b.planned_minutes for b in plan.blocks] == [60, 90, 30]
    nxt = svc.next_block()
    assert nxt.block is not None and nxt.block.start_time == time(9)
    with pytest.raises(ValueError, match="after start_time"):
        save(svc, block("23:30", "05:00"))  # ends after the 04:00 rollover: next logical day


def test_get_plan_heals_an_active_block_whose_session_already_finished(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    # no register_events(bus): the SessionCompleted handler is "lost", as after a crash
    plan = save(svc, block("10:00", "11:00"))
    started = svc.start_block(plan.blocks[0].id)
    clock.advance(minutes=25)
    _finish(seeded, _sid(started), SessionOutcome.DONE)
    seeded.expire_all()
    healed = svc.get_plan()
    assert healed is not None
    assert healed.blocks[0].status == BlockStatus.DONE
    assert healed.blocks[0].actual_minutes == 25
    assert [e.partial for e in _events(BlockCompleted)] == [False]
