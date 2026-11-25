"""Day plans (2026-11): set_day / day_view / update_block / move / carry-over, tutor handlers,
the track rule and export. Clock: Monday 2026-10-26 10:00 London (== UTC)."""

from __future__ import annotations

from datetime import UTC, datetime, time
from typing import Any

import pytest
from sqlalchemy.orm import Session

from backend.core.domain_events import (
    BlockCompleted,
    BlockSkipped,
    PlanCreated,
    TutorSessionEnded,
    TutorSessionStarted,
)
from backend.core.events import DomainEvent, bus
from backend.core.types import BlockKind, BlockStatus, PlanSource, SessionOutcome, SkipReason
from backend.modules.planner import schemas
from backend.modules.planner.models import PlanBlock
from backend.modules.planner.service import (
    BlockNotFoundError,
    BlockStateError,
    OverlapError,
    PlannerService,
    PlanNotFoundError,
    RevisionConflictError,
    on_tutor_session_ended,
    on_tutor_session_started,
    register_events,
)
from backend.modules.planner.tests.conftest import (
    DAY,
    MONDAY_10,
    FakeClock,
    block,
    dblock,
    log_due_item,
    save,
    set_day,
)
from backend.modules.sessions.schemas import SessionFinish
from backend.modules.sessions.service import SessionsService
from backend.modules.tracks.schemas import TrackCreate
from backend.modules.tracks.service import TracksService
from backend.modules.tutor.schemas import AttemptCreate, TutorSessionMode
from backend.modules.tutor.schemas import TrackCreate as TutorTrackCreate
from backend.modules.tutor.schemas import TrackUpdate as TutorTrackUpdate
from backend.modules.tutor.service import TutorService

TOMORROW = "2026-10-27"


def _events[E: DomainEvent](kind: type[E]) -> list[E]:
    return [e for e in bus.published if isinstance(e, kind)]


def _force(db: Session, block_id: int, status: BlockStatus, **fields: object) -> None:
    row = db.get(PlanBlock, block_id)
    assert row is not None
    row.status = status
    for name, value in fields.items():
        setattr(row, name, value)
    db.commit()


def _ids(view: schemas.DayPlanView) -> list[int]:
    return [b.id for b in view.blocks]


# --- set_day ---------------------------------------------------------------------------------


def test_set_day_twice_keeps_one_plan_and_bumps_revision(svc: PlannerService) -> None:
    first = set_day(svc, dblock("09:00", "10:00"), summary="Monday", hard_stop="20:30",
                    work_window_start="09:00")  # fmt: skip
    assert first.exists and first.revision == 1 and first.source == PlanSource.CHAT
    assert first.summary == "Monday" and first.hard_stop == time(20, 30)
    assert first.window.from_plan and first.window.end == time(20, 30)
    assert len(_events(PlanCreated)) == 1

    second = set_day(svc, dblock("11:00", "12:00", "later"), dblock("09:00", "10:00", "first"))
    assert second.plan_id == first.plan_id and second.revision == 2
    assert [b.action for b in second.blocks] == ["first", "later"]
    assert [b.order for b in second.blocks] == [0, 1]
    assert second.summary == "Monday"  # None keeps the stored header
    assert len(_events(PlanCreated)) == 1  # only when the row is new
    assert svc.get_plan(DAY) is not None and svc.get_plan(DAY).revision == 2  # type: ignore[union-attr]


def test_set_day_stale_expected_revision_conflicts_before_writing(svc: PlannerService) -> None:
    first = set_day(svc, dblock("09:00", "10:00", "keep me"))
    set_day(svc, dblock("09:00", "10:00", "keep me"), expected_revision=first.revision)
    with pytest.raises(RevisionConflictError) as caught:
        set_day(svc, dblock("13:00", "14:00", "new"), expected_revision=first.revision)
    assert caught.value.current_revision == 2
    assert caught.value.current.revision == 2
    assert [b.action for b in caught.value.current.blocks] == ["keep me"]
    assert [b.action for b in svc.day_view(DAY).blocks] == ["keep me"]


@pytest.mark.parametrize(
    ("blocks", "extra", "needle"),
    [
        ([dblock("09:00", "10:00"), dblock("09:30", "10:30")], {}, "overlap"),
        (
            [
                dblock("09:00", "10:00", learning_track=None),
                dblock("09:30", "10:30", learning_track=None),
            ],
            {},
            "overlap",
        ),
        ([dblock("10:00", "10:00")], {}, "end_time"),
        ([dblock("12:00", "09:00")], {}, "end_time"),
        ([dblock("09:00", "10:00", topic_slugs=["nonsense", "nope"])], {}, "nonsense, nope"),
        ([dblock("09:00", "10:00", attempt_ids=[4040, 4041])], {}, "4040, 4041"),
        (
            [dblock("09:00", "10:00")],
            {"work_window_start": "20:00", "hard_stop": "09:00"},
            "hard_stop",
        ),
        ([dblock("09:00", "10:00")], {"day_key": "2026-08-01"}, "days in the past"),
    ],
)  # fmt: skip
def test_set_day_validation_rejects_the_whole_call(
    svc: PlannerService, tutor: TutorService, blocks: list[dict[str, object]],
    extra: dict[str, Any], needle: str,
) -> None:  # fmt: skip
    with pytest.raises(ValueError, match=needle):
        set_day(svc, *blocks, **extra)
    assert not svc.day_view(DAY).exists


def test_set_day_replaces_planned_keeps_started_and_finished(
    svc: PlannerService, seeded: Session
) -> None:
    view = set_day(
        svc,
        dblock("09:00", "10:00", "done one"),
        dblock("10:00", "11:00", "skipped one"),
        dblock("11:00", "12:00", "active one"),
        dblock("12:00", "13:00", "planned one"),
    )
    a, b, c, _ = _ids(view)
    _force(seeded, a, BlockStatus.DONE, actual_minutes=55)
    _force(seeded, b, BlockStatus.SKIPPED)
    _force(seeded, c, BlockStatus.ACTIVE)

    with pytest.raises(OverlapError, match="done one") as caught:
        set_day(svc, dblock("09:30", "10:30", "clash"))
    assert "(done)" in str(caught.value) and "09:00–10:00" in str(caught.value)
    with pytest.raises(OverlapError, match="active one"):
        set_day(svc, dblock("11:30", "12:30", "clash"))

    # skipped slot is free; the old planned block is replaced; done/active/skipped are kept
    after = set_day(svc, dblock("10:00", "11:00", "into skipped slot"))
    assert [(x.action, x.status) for x in after.blocks] == [
        ("done one", BlockStatus.DONE),
        ("skipped one", BlockStatus.SKIPPED),
        ("into skipped slot", BlockStatus.PLANNED),
        ("active one", BlockStatus.ACTIVE),
    ]
    assert a in _ids(after) and c in _ids(after)


def test_set_day_warnings(svc: PlannerService, tutor: TutorService) -> None:
    attempt = log_due_item(tutor, "coupon collector")
    view = set_day(
        svc,
        dblock("08:00", "09:30", "too early", attempt_ids=[attempt]),
        dblock("19:30", "21:00", "too late", attempt_ids=[attempt]),
        dblock("12:00", "12:30", "lunch", kind="meal", track_key="probability"),
        work_window_start="09:00",
        hard_stop="20:30",
    )
    text = "\n".join(view.warnings)
    assert "08:00–09:30 too early is outside the work window" in text
    assert "19:30–21:00 too late ends after the 20:30 hard stop" in text
    assert f"attempt {attempt} is linked to 2 blocks" in text
    assert "lunch" in text and "track was ignored" in text
    assert [b.track_key for b in view.blocks if b.kind == BlockKind.MEAL] == [None]
    flags = {b.action: (b.outside_window, b.after_hard_stop) for b in view.blocks}
    assert flags["too early"] == (True, False) and flags["too late"] == (False, True)
    assert svc.day_view(DAY).warnings == []


def test_set_day_links_topics_and_items_and_resolves_track(
    svc: PlannerService, tutor: TutorService
) -> None:
    attempt = log_due_item(tutor, "two sum", track="Code", topic="Hashing")
    view = set_day(
        svc,
        dblock(
            "09:00", "10:00", learning_track="Code", topic_slugs=["hashing"], attempt_ids=[attempt]
        ),
        dblock(
            "10:00",
            "11:00",
            learning_track="Statistics",
            topic_slugs=["Statistics:regression", "regression"],
        ),
    )
    first, second = view.blocks
    assert first.track_key == "leetcode" and first.topic_slugs == ["hashing"]
    assert [(t.track, t.slug, t.name, t.level, t.label) for t in first.topics] == [
        ("code", "hashing", "Hashing", 1, "Exposed")
    ]
    assert [(i.attempt_id, i.due, i.covered) for i in first.items] == [(attempt, True, False)]
    assert second.track_key == "probability" and second.topic_slugs == ["regression"]


# --- track rule ------------------------------------------------------------------------------


def test_track_rule(svc: PlannerService, seeded: Session, tutor: TutorService) -> None:
    TracksService(seeded).create_track(TrackCreate(key="applications", name="Applications", tier=2))
    view = set_day(
        svc,
        dblock("09:00", "09:30", "prob", learning_track="Probability"),
        dblock("09:30", "10:00", "code", learning_track="Code"),
        dblock("10:00", "10:30", "admin", learning_track=None, kind="admin"),
        dblock("10:30", "11:00", "break", learning_track=None, kind="break"),
    )
    assert [b.track_key for b in view.blocks] == [
        "probability", "leetcode", None, None,  # admin: no track unless given
    ]  # fmt: skip

    # the ML learning track has no plan_track_key yet, so its topics cannot derive a track
    ml_block = dblock("11:00", "11:30", "ml", learning_track=None, topic_slugs=["ML:ml-basics"])
    with pytest.raises(ValueError, match="track_key is required for focus blocks"):
        set_day(svc, ml_block)

    TracksService(seeded).create_track(TrackCreate(key="ml_pipelines", name="ML", tier=2))
    tutor.update_track("ML", TutorTrackUpdate(plan_track_key="ml_pipelines"))
    again = set_day(svc, ml_block)
    assert again.blocks[-1].track_key == "ml_pipelines"
    assert again.blocks[-1].learning_track == "ml"


def test_work_block_without_derivable_track_is_rejected(
    svc: PlannerService, tutor: TutorService
) -> None:
    with pytest.raises(ValueError, match=r"track_key is required for focus blocks \(.*\); active"):
        set_day(svc, dblock("09:00", "10:00", learning_track=None))
    # a learning track without a plan_track_key derives nothing
    tutor.add_track(TutorTrackCreate(name="Finance"))
    with pytest.raises(ValueError, match="track_key is required"):
        set_day(svc, dblock("09:00", "10:00", learning_track="Finance"))


def test_save_plan_accepts_trackless_break_and_requires_track_for_work(svc: PlannerService) -> None:
    plan = save(
        svc,
        block("09:00", "10:00"),
        {"start_time": "10:00", "end_time": "10:15", "action": "tea", "kind": "break"},
    )
    assert [b.track_key for b in plan.blocks] == ["probability", None]
    with pytest.raises(ValueError, match="track_key is required"):
        save(svc, {"start_time": "10:00", "end_time": "11:00", "action": "x"}, day_key=TOMORROW)


# --- save_plan keeps what the editor does not know -------------------------------------------


def test_save_plan_keeps_notes_links_and_unsent_fields(
    svc: PlannerService, tutor: TutorService
) -> None:
    view = set_day(
        svc,
        dblock("09:00", "10:00", notes="do `x`", optional=True, priority=1, mode="learn",
               topic_slugs=["expectation"]),
    )  # fmt: skip
    only = view.blocks[0]
    revision = view.revision
    plan = save(svc, {"id": only.id, "start_time": "09:30", "end_time": "10:30",
                      "track_key": "probability", "action": "renamed"})  # fmt: skip
    edited = plan.blocks[0]
    assert (edited.notes, edited.optional, edited.priority) == ("do `x`", True, 1)
    assert (edited.learning_track, edited.mode) == ("probability", "learn")
    assert edited.topic_slugs == ["expectation"] and edited.action == "renamed"
    assert plan.revision == (revision or 0) + 1

    cleared = save(svc, {"id": only.id, "start_time": "09:30", "end_time": "10:30",
                         "track_key": "probability", "action": "renamed",
                         "notes": None, "topic_slugs": [], "priority": 3})  # fmt: skip
    assert cleared.blocks[0].notes is None and cleared.blocks[0].topic_slugs == []
    assert cleared.blocks[0].priority == 3 and cleared.blocks[0].optional is True


def test_save_plan_unknown_topic_and_attempt_are_value_errors(
    svc: PlannerService, tutor: TutorService
) -> None:
    with pytest.raises(ValueError, match="unknown topic slug"):
        save(svc, block("09:00", "10:00", topic_slugs=["zzz"]))
    with pytest.raises(ValueError, match="unknown attempt id"):
        save(svc, block("09:00", "10:00", attempt_ids=[999]))


# --- next_block / start ----------------------------------------------------------------------


def test_next_block_skips_planned_break_and_start_trackless_is_409(svc: PlannerService) -> None:
    view = set_day(
        svc,
        dblock("09:00", "09:15", "tea", learning_track=None, kind="break"),
        dblock("09:15", "10:00", "real work"),
    )
    nxt = svc.next_block(DAY)
    assert nxt.block is not None and nxt.block.action == "real work"
    with pytest.raises(BlockStateError, match="without a track"):
        svc.start_block(view.blocks[0].id)
    only_break = set_day(
        svc, dblock("09:00", "09:15", "tea", learning_track=None, kind="break"), day=TOMORROW
    )
    assert svc.next_block(TOMORROW).block is None
    with pytest.raises(BlockStateError):
        svc.smallest_next_action(only_break.blocks[0].id, schemas.SmallestNextAction(text="x"))


# --- day_view --------------------------------------------------------------------------------


def test_day_view_without_plan_lists_due_items(svc: PlannerService, tutor: TutorService) -> None:
    a = log_due_item(tutor, "item a")
    b = log_due_item(tutor, "item b", track="Code", topic="Hashing")
    view = svc.day_view(None)
    assert not view.exists and view.is_today and view.day_key == DAY
    assert view.plan_id is None and view.blocks == [] and view.revision is None
    assert view.totals.planned_minutes == 0 and view.current_block_id is None
    assert view.coverage.due_items_total == 2 and view.coverage.scheduled == 0
    assert {u.attempt_id for u in view.coverage.unscheduled} == {a, b}
    assert not view.window.from_plan and view.window.start == time(9, 0)
    assert svc.get_plan(DAY) is None  # reading never creates a plan


def test_day_view_coverage_scheduled_unscheduled_and_covered(
    svc: PlannerService, tutor: TutorService, clock: FakeClock
) -> None:
    linked = log_due_item(tutor, "linked item")
    loose = log_due_item(tutor, "loose item", topic="Conditional probability")
    view = set_day(svc, dblock("09:00", "10:00", attempt_ids=[linked]))
    assert view.coverage.due_items_total == 2 and view.coverage.scheduled == 1
    assert view.coverage.covered == 0
    assert [u.attempt_id for u in view.coverage.unscheduled] == [loose]

    # a tutor session started for the block re-logs the linked item (right this time)
    block_id = view.blocks[0].id
    session = tutor.start_session(TutorSessionMode.REVIEW, "review", plan_block_id=block_id)
    tutor.log_attempt(
        schemas_attempt(session.id, "linked item", result="correct"),
    )
    covered = svc.day_view(DAY)
    item = covered.blocks[0].items[0]
    assert item.attempt_id == linked and item.covered and not item.due
    assert covered.coverage.covered == 1
    assert [t.tutor_session_id for t in covered.blocks[0].tutor_sessions] == [session.id]
    assert [u.attempt_id for u in covered.coverage.unscheduled] == [loose]

    # re-logged in an UNLINKED session does not count as covered
    tutor.end_session(session.id)
    other_item = log_due_item(tutor, "second")
    svc.update_block(block_id, _patch(attempt_ids=[linked, other_item]))
    plain = tutor.start_session(TutorSessionMode.REVIEW, "elsewhere").id
    tutor.log_attempt(schemas_attempt(plain, "second", result="correct"))
    view2 = svc.day_view(DAY)
    flags = {i.attempt_id: i.covered for i in view2.blocks[0].items}
    assert flags == {linked: True, other_item: False}


def schemas_attempt(session_id: int, item: str, *, result: str) -> AttemptCreate:
    return AttemptCreate.model_validate(
        {
            "session_id": session_id,
            "learning_track": "Probability",
            "topic": "Expectation",
            "item": item,
            "result": result,
            "target_seconds": 120,
            "time_seconds": 30,
        }
    )


def test_current_block_only_for_today(svc: PlannerService, clock: FakeClock) -> None:
    set_day(svc, dblock("09:00", "10:30", "now"), dblock("11:00", "12:00", "later"))
    set_day(svc, dblock("09:00", "10:30", "tomorrow"), day=TOMORROW)
    today = svc.day_view(DAY)
    assert today.current_block_id == today.blocks[0].id  # 10:00 is inside 09:00-10:30
    assert svc.day_view(TOMORROW).current_block_id is None
    clock.set(datetime(2026, 10, 26, 10, 30, tzinfo=UTC))  # end is exclusive
    assert svc.day_view(DAY).current_block_id is None
    clock.set(datetime(2026, 10, 26, 11, 0, tzinfo=UTC))
    again = svc.day_view(DAY)
    assert again.current_block_id == again.blocks[1].id


def test_skipped_block_is_never_current(svc: PlannerService, seeded: Session) -> None:
    view = set_day(svc, dblock("09:00", "10:30"))
    _force(seeded, view.blocks[0].id, BlockStatus.SKIPPED)
    assert svc.day_view(DAY).current_block_id is None


def test_day_view_totals(svc: PlannerService, seeded: Session) -> None:
    view = set_day(
        svc,
        dblock("09:00", "10:00", "p", learning_track="Probability"),
        dblock("10:00", "10:30", "c", learning_track="Code", kind="project", track_key="fpga"),
        dblock("10:30", "11:00", "skip me", learning_track="Probability"),
        dblock("11:00", "11:30", "gone", learning_track="Probability"),
        dblock("12:00", "12:30", "lunch", learning_track=None, kind="meal"),
    )
    p, _, skipped, gone, _ = _ids(view)
    _force(seeded, p, BlockStatus.DONE, actual_minutes=50)
    _force(seeded, skipped, BlockStatus.SKIPPED)
    _force(seeded, gone, BlockStatus.MOVED)
    totals = svc.day_view(DAY).totals
    assert totals.planned_minutes == 90
    assert totals.by_track == {"probability": 60, "code": 30}
    assert totals.by_kind == {"focus": 60, "project": 30}
    assert totals.done_minutes == 50


def test_today_at_half_past_midnight_on_the_day_the_clocks_change(
    svc: PlannerService, clock: FakeClock
) -> None:
    # 00:30 BST on Sunday 2026-10-25 (the night the clocks go back) is still Saturday's day.
    clock.set(datetime(2026, 10, 24, 23, 30, tzinfo=UTC))
    view = svc.day_view(None)
    assert view.day_key == "2026-10-24" and view.is_today
    set_day(svc, dblock("23:00", "23:50", "late"), dblock("00:10", "00:50", "after midnight"),
            day="2026-10-24")  # fmt: skip
    current = svc.day_view(None)
    assert current.current_block_id == current.blocks[-1].id  # 00:10-00:50 sorts last
    assert [b.action for b in current.blocks] == ["late", "after midnight"]
    clock.set(datetime(2026, 10, 25, 3, 59, tzinfo=UTC))  # 03:59 GMT: still Saturday
    assert svc.day_view(None).day_key == "2026-10-24"
    clock.set(datetime(2026, 10, 25, 4, 0, tzinfo=UTC))
    assert svc.day_view(None).day_key == "2026-10-25"


# --- update_block ----------------------------------------------------------------------------


def _one(svc: PlannerService, *extra: dict[str, object]) -> int:
    return set_day(svc, dblock("09:00", "10:00", "target"), *extra).blocks[0].id


def _patch(**fields: object) -> schemas.BlockUpdate:
    return schemas.BlockUpdate.model_validate(fields)


def test_update_block_done_fills_actual_end_and_publishes(
    svc: PlannerService, clock: FakeClock
) -> None:
    block_id = _one(svc)
    before = svc.day_view(DAY).revision
    out = svc.update_block(block_id, _patch(status="done", status_note="went well"))
    assert out.status == BlockStatus.DONE and out.status_note == "went well"
    assert out.actual_end == MONDAY_10
    assert out.actual_start is None  # never invented: only a session sets it
    assert out.actual_minutes is None  # never assumed
    completed = _events(BlockCompleted)
    assert len(completed) == 1 and completed[0].partial is False
    assert completed[0].track_key == "probability" and completed[0].actual_minutes == 0
    assert svc.day_view(DAY).revision == (before or 0) + 1
    assert svc.day_view(DAY).status.value == "closed"  # type: ignore[union-attr]


def test_update_block_partial_skipped_and_undo(svc: PlannerService) -> None:
    ids = set_day(svc, dblock("09:00", "10:00"), dblock("10:00", "11:00")).blocks
    first, second = ids[0].id, ids[1].id
    part = svc.update_block(first, _patch(status="partial"))
    assert part.status == BlockStatus.PARTIAL and _events(BlockCompleted)[-1].partial
    done = svc.update_block(first, _patch(status="done"))  # partial -> done is allowed
    assert done.status == BlockStatus.DONE
    with pytest.raises(BlockStateError, match="cannot become partial"):
        svc.update_block(first, _patch(status="partial"))

    skipped = svc.update_block(second, _patch(status="skipped", status_note="ill"))
    assert skipped.status == BlockStatus.SKIPPED
    assert (skipped.skip_reason, skipped.skip_note) == (SkipReason.OTHER, "ill")
    event = _events(BlockSkipped)[-1]
    assert (event.block_id, event.reason, event.note) == (second, SkipReason.OTHER, "ill")

    undone = svc.update_block(first, _patch(status="planned"))
    assert undone.status == BlockStatus.PLANNED
    assert undone.actual_start is None and undone.actual_end is None
    assert undone.status_note is None
    again = svc.update_block(second, _patch(status="planned"))
    assert again.skip_reason is None and again.skip_note is None and again.status_note is None


def test_update_block_planned_to_planned_is_a_noop_and_moved_cannot_change(
    svc: PlannerService, seeded: Session
) -> None:
    block_id = _one(svc)
    assert svc.update_block(block_id, _patch(status="planned", notes="n")).notes == "n"
    _force(seeded, block_id, BlockStatus.MOVED)
    with pytest.raises(BlockStateError):
        svc.update_block(block_id, _patch(status="planned"))
    with pytest.raises(BlockNotFoundError):
        svc.update_block(999, _patch(notes="x"))


def test_update_block_running_focus_session_is_409(svc: PlannerService) -> None:
    block_id = _one(svc)
    started = svc.start_block(block_id)
    with pytest.raises(BlockStateError, match="finish its session first"):
        svc.update_block(block_id, _patch(status="done"))
    SessionsService(svc.session).finish(
        started.session_id or 0, SessionFinish(focus_rating=4, outcome=SessionOutcome.DONE)
    )
    # finished focus session: the block self-heals to done first, then 'done' is a no-op
    assert svc.update_block(block_id, _patch(status="done")).status == BlockStatus.DONE


def test_update_block_fields_times_and_overlap(svc: PlannerService, tutor: TutorService) -> None:
    view = set_day(svc, dblock("09:00", "10:00", "a"), dblock("10:00", "11:00", "b"))
    a, b = view.blocks[0].id, view.blocks[1].id
    out = svc.update_block(
        a,
        _patch(notes="detail", optional=True, priority=3, action="A!", mode="learn",
               topic_slugs=["hashing"], learning_track="Code"),
    )  # fmt: skip
    assert (out.notes, out.optional, out.priority, out.action) == ("detail", True, 3, "A!")
    assert (out.mode, out.learning_track, out.topic_slugs) == ("learn", "code", ["hashing"])
    untouched = svc.update_block(a, _patch(priority=2))
    assert untouched.notes == "detail" and untouched.topic_slugs == ["hashing"]
    cleared = svc.update_block(a, _patch(notes=None, topic_slugs=[]))
    assert cleared.notes is None and cleared.topic_slugs == []

    moved = svc.update_block(a, _patch(start_time="08:00", end_time="09:30"))
    assert moved.planned_minutes == 90 and moved.start_time == time(8, 0)
    with pytest.raises(OverlapError, match="↔"):
        svc.update_block(a, _patch(start_time="09:30", end_time="10:30"))
    with pytest.raises(ValueError, match="end_time"):
        svc.update_block(a, _patch(start_time="09:00", end_time="09:00"))
    with pytest.raises(ValueError, match="unknown topic slug"):
        svc.update_block(a, _patch(topic_slugs=["zzz"]))
    # a skipped neighbour does not block the slot
    svc.update_block(b, _patch(status="skipped"))
    assert svc.update_block(a, _patch(start_time="09:30", end_time="10:30")).order == 0
    # undo into an occupied slot is refused
    svc.update_block(a, _patch(start_time="10:00", end_time="11:00"))
    with pytest.raises(OverlapError):
        svc.update_block(b, _patch(status="planned"))


# --- move / carry over -----------------------------------------------------------------------


def test_move_planned_block_copies_links_and_marks_original_moved(
    svc: PlannerService, tutor: TutorService
) -> None:
    attempt = log_due_item(tutor, "moving item")
    view = set_day(
        svc,
        dblock("09:00", "10:00", "move me", notes="n", optional=True, priority=1, mode="learn",
               topic_slugs=["expectation"], attempt_ids=[attempt], review_item_ids=[7]),
        hard_stop="20:00", work_window_start="09:00",
    )  # fmt: skip
    block_id = view.blocks[0].id
    result = svc.move_block(block_id, schemas.BlockMove(to_day_key=TOMORROW))
    assert result.original.status == BlockStatus.MOVED
    assert result.original.moved_to_block_id == result.moved_to.id
    copy = result.moved_to
    assert copy.status == BlockStatus.PLANNED and copy.session_id is None
    assert (copy.start_time, copy.end_time) == (time(9, 0), time(10, 0))  # own slot is free
    assert (copy.notes, copy.optional, copy.priority, copy.mode) == ("n", True, 1, "learn")
    assert copy.topic_slugs == ["expectation"] and copy.attempt_ids == [attempt]
    assert copy.review_item_ids == [7]
    target = svc.day_view(TOMORROW)
    assert target.source == PlanSource.CARRYOVER and target.hard_stop == time(20, 0)
    assert target.revision == 1
    assert svc.day_view(DAY).revision == 2  # created (1) + moved (2)
    assert svc.day_view(DAY).blocks[0].status == BlockStatus.MOVED
    assert [e.day_key for e in _events(PlanCreated)] == [DAY, TOMORROW]
    with pytest.raises(BlockStateError, match="only planned and partial"):
        svc.move_block(block_id, schemas.BlockMove(to_day_key=TOMORROW))


def test_move_partial_stays_partial_with_link(svc: PlannerService, seeded: Session) -> None:
    block_id = _one(svc)
    _force(seeded, block_id, BlockStatus.PARTIAL, actual_minutes=25)
    result = svc.move_block(block_id, schemas.BlockMove(to_day_key=TOMORROW))
    assert result.original.status == BlockStatus.PARTIAL and result.original.actual_minutes == 25
    assert result.original.moved_to_block_id == result.moved_to.id
    assert result.original.status_note == f"remainder moved to {TOMORROW}"
    with pytest.raises(BlockStateError, match="already"):
        svc.move_block(block_id, schemas.BlockMove(to_day_key=TOMORROW))


def test_move_errors_and_explicit_times(svc: PlannerService) -> None:
    view = set_day(
        svc,
        dblock("09:00", "10:00", "w"),
        dblock("10:00", "10:15", "tea", learning_track=None, kind="break"),
    )
    work, tea = view.blocks[0].id, view.blocks[1].id
    with pytest.raises(BlockStateError, match="breaks and meals"):
        svc.move_block(tea, schemas.BlockMove(to_day_key=TOMORROW))
    with pytest.raises(ValueError, match="differ"):
        svc.move_block(work, schemas.BlockMove(to_day_key=DAY))
    with pytest.raises(ValueError, match="together"):
        svc.move_block(work, schemas.BlockMove(to_day_key=TOMORROW, start_time=time(9, 0)))
    with pytest.raises(ValueError, match="end_time"):
        svc.move_block(
            work, schemas.BlockMove(to_day_key=TOMORROW, start_time=time(9, 0), end_time=time(9, 0))
        )
    assert not svc.day_view(TOMORROW).exists  # failed moves leave nothing behind
    ok = svc.move_block(
        work, schemas.BlockMove(to_day_key=TOMORROW, start_time=time(14, 0), end_time=time(15, 0))
    )
    assert ok.moved_to.start_time == time(14, 0)
    other = set_day(svc, dblock("09:00", "10:00", "other"), day="2026-10-28")
    with pytest.raises(OverlapError):
        svc.move_block(
            other.blocks[0].id,
            schemas.BlockMove(to_day_key=TOMORROW, start_time=time(14, 30), end_time=time(15, 30)),
        )


def test_carry_over_places_in_first_free_slot_and_reports_unmoved(
    svc: PlannerService, seeded: Session
) -> None:
    yesterday = "2026-10-25"
    view = set_day(
        svc,
        dblock("09:00", "10:00", "planned"),
        dblock("10:00", "11:00", "partial"),
        dblock("11:00", "11:30", "done"),
        dblock("11:30", "11:45", "tea", learning_track=None, kind="break"),
        dblock("12:00", "12:30", "lunch", learning_track=None, kind="meal"),
        dblock("13:00", "14:00", "too long for the gap"),
        day=yesterday,
    )
    ids = _ids(view)
    _force(seeded, ids[1], BlockStatus.PARTIAL, actual_minutes=20)
    _force(seeded, ids[2], BlockStatus.DONE)
    # tomorrow-ish target (today) already has blocks; "now" is 10:00 so nothing before 10:00
    set_day(svc, dblock("10:00", "12:00", "occupied"), dblock("13:00", "14:30", "afternoon"))
    result = svc.carry_over(schemas.CarryOverRequest(from_day_key=yesterday, to_day_key=DAY))
    placed = {m.original.action: m.moved_to for m in result.moved}
    assert set(placed) == {"planned", "partial", "too long for the gap"}
    assert (placed["planned"].start_time, placed["planned"].end_time) == (time(12, 0), time(13, 0))
    # the partial block (60 planned, 20 worked) carries its 40-minute remainder only
    assert (placed["partial"].start_time, placed["partial"].end_time) == (
        time(14, 30),
        time(15, 10),
    )
    assert placed["partial"].planned_minutes == 40
    assert placed["too long for the gap"].start_time == time(15, 10)
    assert result.unmoved == []
    assert result.plan is not None and result.plan.id == svc.day_view(DAY).plan_id
    after = svc.day_view(yesterday)
    statuses = {b.action: b.status for b in after.blocks}
    assert statuses == {
        "planned": BlockStatus.MOVED,
        "partial": BlockStatus.PARTIAL,
        "done": BlockStatus.DONE,
        "tea": BlockStatus.PLANNED,
        "lunch": BlockStatus.PLANNED,
        "too long for the gap": BlockStatus.MOVED,
    }
    # a second run moves nothing (everything is moved / linked / not movable)
    again = svc.carry_over(schemas.CarryOverRequest(from_day_key=yesterday, to_day_key=DAY))
    assert again.moved == [] and again.unmoved == []


def test_carry_over_without_free_slot_is_unmoved(svc: PlannerService) -> None:
    set_day(svc, dblock("09:00", "10:00", "stuck"), day="2026-10-25")
    set_day(svc, dblock("09:00", "22:30", "wall"), day=TOMORROW)
    result = svc.carry_over(
        schemas.CarryOverRequest(from_day_key="2026-10-25", to_day_key=TOMORROW)
    )
    assert result.moved == [] and len(result.unmoved) == 1
    assert "no free slot" in result.unmoved[0].reason
    assert result.unmoved[0].block.status == BlockStatus.PLANNED
    assert svc.day_view("2026-10-25").blocks[0].moved_to_block_id is None


def test_carry_over_errors(svc: PlannerService) -> None:
    with pytest.raises(PlanNotFoundError):
        svc.carry_over(schemas.CarryOverRequest(from_day_key="2026-10-25", to_day_key=DAY))
    with pytest.raises(ValueError, match="differ"):
        svc.carry_over(schemas.CarryOverRequest(from_day_key=DAY, to_day_key=DAY))


def test_carry_over_creates_target_plan_with_source_window(svc: PlannerService) -> None:
    set_day(svc, dblock("20:00", "21:00", "late"), day="2026-10-25",
            work_window_start="08:00", hard_stop="22:00")  # fmt: skip
    result = svc.carry_over(
        schemas.CarryOverRequest(from_day_key="2026-10-25", to_day_key=TOMORROW)
    )
    assert len(result.moved) == 1
    view = svc.day_view(TOMORROW)
    assert view.source == PlanSource.CARRYOVER and view.work_window_start == time(8, 0)
    assert view.blocks[0].start_time == time(20, 0)


# --- tutor handlers --------------------------------------------------------------------------


def test_tutor_session_started_marks_block_active(svc: PlannerService, seeded: Session) -> None:
    view = set_day(svc, dblock("09:00", "10:00"), dblock("10:00", "11:00"))
    first, second = view.blocks[0].id, view.blocks[1].id
    _force(seeded, second, BlockStatus.DONE)
    seeded.expire_all()
    on_tutor_session_started(TutorSessionStarted(session_id=1, day_key=DAY, plan_block_id=first))
    on_tutor_session_started(TutorSessionStarted(session_id=2, day_key=DAY, plan_block_id=second))
    on_tutor_session_started(TutorSessionStarted(session_id=3, day_key=DAY, plan_block_id=None))
    on_tutor_session_started(TutorSessionStarted(session_id=4, day_key=DAY, plan_block_id=999))
    seeded.expire_all()
    after = {b.id: b for b in svc.day_view(DAY).blocks}
    assert after[first].status == BlockStatus.ACTIVE and after[first].actual_start == MONDAY_10
    assert after[second].status == BlockStatus.DONE and after[second].actual_start == MONDAY_10
    assert svc.day_view(DAY).status.value == "active"  # type: ignore[union-attr]


def test_tutor_session_end_closes_block_through_the_bus(
    svc: PlannerService, tutor: TutorService, seeded: Session, clock: FakeClock
) -> None:
    register_events(bus)
    view = set_day(
        svc, dblock("09:00", "10:00"), dblock("10:00", "11:00"), dblock("11:00", "12:00")
    )
    ids = _ids(view)
    outcomes = {}
    for block_id, status in zip(ids, ("done", "partial", "skipped"), strict=True):
        session = tutor.start_session(TutorSessionMode.LEARN, "learn", plan_block_id=block_id)
        seeded.expire_all()
        assert svc.get_block(block_id).status == BlockStatus.ACTIVE
        clock.advance(minutes=40)
        tutor.end_session(session.id, block_status=status)  # type: ignore[arg-type]
        seeded.expire_all()
        outcomes[block_id] = svc.get_block(block_id)
        clock.advance(minutes=5)
    done, partial, skipped = (outcomes[i] for i in ids)
    assert done.status == BlockStatus.DONE and done.actual_minutes == 40
    assert done.actual_end == datetime(2026, 10, 26, 10, 40, tzinfo=UTC)
    assert done.actual_start == MONDAY_10
    assert partial.status == BlockStatus.PARTIAL and partial.actual_minutes == 40
    assert skipped.status == BlockStatus.SKIPPED and skipped.skip_reason == SkipReason.OTHER
    assert [e.partial for e in _events(BlockCompleted)] == [False, True]
    assert [e.block_id for e in _events(BlockSkipped)] == [ids[2]]


def test_tutor_session_end_default_is_done_and_accumulates_minutes(
    svc: PlannerService, tutor: TutorService, seeded: Session, clock: FakeClock
) -> None:
    register_events(bus)
    block_id = _one(svc)
    _force(seeded, block_id, BlockStatus.PARTIAL, actual_minutes=10)  # earlier partial work
    first = tutor.start_session(TutorSessionMode.LEARN, "again", plan_block_id=block_id)
    seeded.expire_all()
    assert svc.get_block(block_id).status == BlockStatus.ACTIVE  # partial -> active
    clock.advance(minutes=30)
    tutor.end_session(first.id)
    seeded.expire_all()
    out = svc.get_block(block_id)
    assert out.status == BlockStatus.DONE and out.actual_minutes == 40


def test_tutor_session_end_ignored_when_block_not_active_or_focus_running(
    svc: PlannerService, seeded: Session
) -> None:
    planned = _one(svc)
    on_tutor_session_ended(
        TutorSessionEnded(session_id=1, day_key=DAY, attempts=0, plan_block_id=planned,
                          block_status="done", ended_at=MONDAY_10)
    )  # fmt: skip
    on_tutor_session_ended(TutorSessionEnded(session_id=1, day_key=DAY, attempts=0))
    seeded.expire_all()
    assert svc.get_block(planned).status == BlockStatus.PLANNED
    assert _events(BlockCompleted) == []

    started = svc.start_block(planned)  # a focus session is running on the block
    on_tutor_session_ended(
        TutorSessionEnded(session_id=1, day_key=DAY, attempts=0, plan_block_id=planned,
                          block_status="done", ended_at=MONDAY_10)
    )  # fmt: skip
    seeded.expire_all()
    assert svc.get_block(planned).status == BlockStatus.ACTIVE and started.session_id
    assert _events(BlockCompleted) == []


def test_plan_status_closed_counts_moved_blocks(svc: PlannerService) -> None:
    view = set_day(svc, dblock("09:00", "10:00", "a"), dblock("10:00", "11:00", "b"))
    svc.update_block(view.blocks[0].id, _patch(status="done"))
    svc.move_block(view.blocks[1].id, schemas.BlockMove(to_day_key=TOMORROW))
    assert svc.day_view(DAY).status.value == "closed"  # type: ignore[union-attr]
    stats = svc.completion_stats(DAY, DAY)
    # a carried-over block was planned for this day and not done on it: it counts against it
    assert (stats.planned, stats.done, stats.moved, stats.completion_rate) == (2, 1, 1, 0.5)


# --- reviewer fixes (2026-11-17) ---------------------------------------------------------------


def test_replanning_the_target_day_restores_carried_over_sources(svc: PlannerService) -> None:
    """set_day drops planned blocks; a dropped carried-over copy gives its source back."""
    src = set_day(svc, dblock("09:00", "10:00", "carry me"), day="2026-10-25")
    moved = svc.move_block(src.blocks[0].id, schemas.BlockMove(to_day_key=DAY))
    assert moved.original.status == BlockStatus.MOVED
    view = set_day(svc, dblock("13:00", "14:00", "fresh plan"))
    assert [b.action for b in view.blocks] == ["fresh plan"]
    assert any("carried over here" in w for w in view.warnings)
    restored = svc.get_block(src.blocks[0].id)
    assert restored.status == BlockStatus.PLANNED and restored.moved_to_block_id is None


def test_editor_save_and_delete_plan_restore_carried_over_sources(
    svc: PlannerService, seeded: Session
) -> None:
    src = set_day(
        svc,
        dblock("09:00", "10:00", "planned one"),
        dblock("10:00", "11:00", "half"),
        day="2026-10-25",
    )
    planned_id, partial_id = _ids(src)
    _force(seeded, partial_id, BlockStatus.PARTIAL, actual_minutes=30)
    svc.move_block(planned_id, schemas.BlockMove(to_day_key=DAY))
    svc.move_block(partial_id, schemas.BlockMove(to_day_key=DAY))
    assert svc.get_block(partial_id).status_note == f"remainder moved to {DAY}"
    # the editor saves the target day without the copies
    save(svc, block("15:00", "16:00"), day_key=DAY)
    assert svc.get_block(planned_id).status == BlockStatus.PLANNED
    half = svc.get_block(partial_id)
    assert half.status == BlockStatus.PARTIAL and half.moved_to_block_id is None
    assert half.status_note is None and half.actual_minutes == 30
    # and deleting a day with carried-over copies does the same
    svc.move_block(planned_id, schemas.BlockMove(to_day_key=TOMORROW))
    assert svc.get_block(planned_id).status == BlockStatus.MOVED
    svc.delete_plan(TOMORROW)
    assert svc.get_block(planned_id).status == BlockStatus.PLANNED


def test_coverage_keeps_covered_items_in_the_totals(
    svc: PlannerService, tutor: TutorService
) -> None:
    a = log_due_item(tutor, "A")
    b = log_due_item(tutor, "B")
    view = set_day(svc, dblock("09:00", "10:00", "reviews", attempt_ids=[a, b]))
    block_id = view.blocks[0].id
    assert (view.coverage.due_items_total, view.coverage.scheduled, view.coverage.covered) == (
        2,
        2,
        0,
    )
    sid = tutor.start_session(TutorSessionMode.REVIEW, "r", plan_block_id=block_id).id
    tutor.log_attempt(
        AttemptCreate.model_validate(
            {
                "session_id": sid,
                "learning_track": "Probability",
                "topic": "Expectation",
                "item": "A",
                "result": "correct",
                "hint_rung": 0,
                "target_seconds": 120,
                "time_seconds": 60,
            }
        )
    )
    tutor.end_session(sid)
    after = svc.day_view(DAY)
    # A is superseded (no longer "due") but it was covered today: the totals must not shrink
    assert (after.coverage.due_items_total, after.coverage.scheduled, after.coverage.covered) == (
        2,
        2,
        1,
    )
    assert [i.covered for i in after.blocks[0].items] == [True, False]


def test_undo_rules(svc: PlannerService, seeded: Session) -> None:
    """active → planned is allowed without a focus session; undo after a carry-over is not."""
    view = set_day(svc, dblock("09:00", "10:00", "a"), dblock("10:00", "11:00", "b"))
    a_id, b_id = _ids(view)
    on_tutor_session_started(TutorSessionStarted(session_id=1, day_key=DAY, plan_block_id=a_id))
    seeded.expire_all()
    assert svc.get_block(a_id).status == BlockStatus.ACTIVE
    back = svc.update_block(a_id, _patch(status="planned"))
    assert back.status == BlockStatus.PLANNED and back.actual_start is None

    _force(seeded, b_id, BlockStatus.PARTIAL, actual_minutes=15)
    svc.move_block(b_id, schemas.BlockMove(to_day_key=TOMORROW))
    with pytest.raises(BlockStateError, match="carried over"):
        svc.update_block(b_id, _patch(status="planned"))


def test_partial_with_nothing_left_is_not_carried(svc: PlannerService, seeded: Session) -> None:
    block_id = _one(svc)
    _force(seeded, block_id, BlockStatus.PARTIAL, actual_minutes=58)  # of 60 planned
    with pytest.raises(BlockStateError, match="nothing to carry over"):
        svc.move_block(block_id, schemas.BlockMove(to_day_key=TOMORROW))
    result = svc.carry_over(schemas.CarryOverRequest(from_day_key=DAY, to_day_key=TOMORROW))
    assert result.moved == [] and "nothing to carry over" in result.unmoved[0].reason


def test_editor_save_checks_expected_revision(svc: PlannerService) -> None:
    out = save(svc, block("09:00", "10:00"))
    assert out.revision == 1
    with pytest.raises(RevisionConflictError, match="revision 1, not 0"):
        save(svc, block("09:00", "10:00"), expected_revision=0)
    assert save(svc, block("09:00", "10:30"), expected_revision=1).revision == 2


def test_set_day_empty_string_clears_summary_and_deferred(svc: PlannerService) -> None:
    first = set_day(svc, dblock("09:00", "10:00"), summary="S", deferred_notes="D")
    assert (first.summary, first.deferred_notes) == ("S", "D")
    kept = set_day(svc, dblock("09:00", "10:00"))
    assert (kept.summary, kept.deferred_notes) == ("S", "D")
    cleared = set_day(svc, dblock("09:00", "10:00"), summary="", deferred_notes="  ")
    assert (cleared.summary, cleared.deferred_notes) == (None, None)


# --- export ----------------------------------------------------------------------------------


def test_export_day(svc: PlannerService) -> None:
    assert svc.export_day(DAY) == []
    view = set_day(
        svc,
        dblock("09:00", "10:30", "study", notes="the details"),
        dblock("10:30", "10:45", "tea", learning_track=None, kind="break"),
        dblock("00:30", "01:00", "after midnight"),
    )
    events = svc.export_day(DAY)
    assert [e.title for e in events] == ["study", "after midnight"]
    first = events[0]
    assert first.uid == f"focusos-block-{view.blocks[0].id}" and first.block_id == view.blocks[0].id
    assert first.start == datetime(2026, 10, 26, 9, 0, tzinfo=first.start.tzinfo)
    assert first.start.utcoffset() is not None
    assert (first.end - first.start).total_seconds() == 90 * 60
    assert first.description == "the details" and first.status == BlockStatus.PLANNED
    assert events[1].start.day == 27  # after the rollover hour belongs to the next calendar date
    assert first.external_id is None


# --- 2026-11-17 fixes: fresh block responses, topic tracks, kind-first tracks -----------------


def test_update_block_response_equals_the_day_view_block(
    svc: PlannerService, tutor: TutorService
) -> None:
    """update_block used to return the in-memory row (no topics/items); now it is the same
    serialised block get_day_plan shows."""
    attempt = log_due_item(tutor, "two sum", track="Code", topic="Hashing")
    view = set_day(
        svc, dblock("09:00", "10:00", "ml", learning_track="Code"), work_window_start="09:30"
    )
    block_id = view.blocks[0].id
    out = svc.update_block(
        block_id, _patch(topic_slugs=["hashing", "graphs"], attempt_ids=[attempt])
    )
    assert isinstance(out, schemas.DayBlockOut)
    assert [(t.slug, t.label) for t in out.topics] == [
        ("hashing", "Exposed"),
        ("graphs", "Unseen"),
    ]
    assert [(i.attempt_id, i.due) for i in out.items] == [(attempt, True)]
    assert out.outside_window is True
    assert out == next(b for b in svc.day_view(DAY).blocks if b.id == block_id)
    assert svc.get_block(block_id) == out


def test_topic_track_errors_are_reported_separately(
    svc: PlannerService, tutor: TutorService
) -> None:
    with pytest.raises(ValueError, match=r"^unknown topic slug\(s\): zzz$"):
        set_day(svc, dblock("09:00", "10:00", learning_track="Code", topic_slugs=["zzz"]))
    with pytest.raises(
        ValueError,
        match=r"^topic\(s\) expectation, conditional-probability \(track probability\) don't match "
        r"block track code$",
    ):
        set_day(svc, dblock("09:00", "10:00", learning_track="Code",
                            topic_slugs=["expectation", "conditional-probability"]))  # fmt: skip
    with pytest.raises(ValueError) as err:  # both problems in one call are both listed
        set_day(
            svc, dblock("09:00", "10:00", learning_track="Code", topic_slugs=["zzz", "regression"])
        )
    assert "unknown topic slug(s): zzz" in str(err.value)
    assert "topic(s) regression (track statistics) don't match block track code" in str(err.value)
    # a block without a learning track is measured against its first topic's track
    with pytest.raises(
        ValueError, match=r"\(track code\) don't match block track probability \(taken from"
    ):
        set_day(
            svc,
            dblock("09:00", "10:00", learning_track=None, topic_slugs=["expectation", "hashing"]),
        )
    # update_block applies the same rule, with the block's stored track
    view = set_day(svc, dblock("09:00", "10:00", learning_track="Code"))
    with pytest.raises(
        ValueError, match=r"^topic\(s\) expectation \(track probability\) don't match"
    ):
        svc.update_block(view.blocks[0].id, _patch(topic_slugs=["expectation"]))
    assert svc.update_block(view.blocks[0].id, _patch(topic_slugs=["hashing"])).topic_slugs == [
        "hashing"
    ]


def test_review_blocks_may_mix_tracks(svc: PlannerService, tutor: TutorService) -> None:
    view = set_day(
        svc,
        dblock("09:00", "09:30", "evening recall", kind="review", learning_track="Code",
               topic_slugs=["expectation", "hashing"]),
        dblock("09:30", "10:00", "recall without area", kind="review", learning_track=None,
               topic_slugs=["expectation", "hashing"]),
        dblock("10:00", "10:30", "explicit track", kind="review", learning_track="Code",
               topic_slugs=["expectation"], track_key="fpga"),
    )  # fmt: skip
    mixed, no_area, explicit = view.blocks
    assert [t.track for t in mixed.topics] == ["probability", "code"]
    assert mixed.track_key == "leetcode"  # the block's learning track decides
    assert (
        no_area.track_key == "probability" and no_area.learning_track == "probability"
    )  # first topic's track
    assert explicit.track_key == "fpga"
    # editing a review block's links keeps mixing allowed; its track still follows its track
    out = svc.update_block(mixed.id, _patch(topic_slugs=["conditional-probability", "hashing"]))
    assert sorted(t.slug for t in out.topics) == ["conditional-probability", "hashing"]
    assert out.track_key == "leetcode"


def test_track_rule_is_kind_first(
    svc: PlannerService, seeded: Session, tutor: TutorService
) -> None:
    tracks = TracksService(seeded)
    tracks.create_track(TrackCreate(key="projects", name="Projects", tier=2))
    tracks.create_track(TrackCreate(key="wifi_scanner", name="WiFi", tier=2))
    tracks.create_track(TrackCreate(key="applications", name="Applications", tier=1))
    view = set_day(
        svc,
        dblock("09:00", "09:30", "study", learning_track="Code"),
        dblock("09:30", "10:00", "review", kind="review", learning_track="Probability"),
        dblock("10:00", "10:30", "habit", kind="habit", learning_track="Probability"),
        dblock("10:30", "11:00", "WiFi DSP project", kind="project", learning_track="Code"),
        dblock("11:00", "11:30", "named project", kind="project", learning_track="Code",
               track_key="wifi_scanner"),
        dblock("11:30", "12:00", "Buffer", kind="admin", learning_track="Code"),
        dblock("12:00", "12:30", "Send applications", kind="admin", track_key="applications"),
        dblock("12:30", "13:00", "lunch", kind="meal", learning_track=None),
        dblock("13:00", "13:15", "tea", kind="break", learning_track=None),
        dblock("13:15", "13:30", "out", kind="unavailable", learning_track=None),
        dblock("13:30", "13:35", "HARD STOP", kind="stop", learning_track=None),
    )  # fmt: skip
    assert [(b.kind.value, b.track_key) for b in view.blocks] == [
        ("focus", "leetcode"), ("review", "probability"), ("habit", "probability"),
        ("project", "projects"), ("project", "wifi_scanner"),
        ("admin", None), ("admin", "applications"),
        ("meal", None), ("break", None), ("unavailable", None), ("stop", None),
    ]  # fmt: skip
    # the editor path derives the same way; a trackless admin block is done/moved, never started
    plan = save(
        svc,
        {"start_time": "14:00", "end_time": "14:30", "action": "p", "kind": "project"},
        {"start_time": "14:30", "end_time": "15:00", "action": "a", "kind": "admin"},
        day_key=TOMORROW,
    )
    assert [b.track_key for b in plan.blocks] == ["projects", None]
    admin = plan.blocks[1]
    with pytest.raises(BlockStateError, match="without a track"):
        svc.start_block(admin.id)
    assert svc.next_block(TOMORROW).block is not None
    assert svc.next_block(TOMORROW).block.track_key == "projects"  # type: ignore[union-attr]
    assert svc.update_block(admin.id, _patch(status="done")).status == BlockStatus.DONE


def test_project_without_a_projects_track_is_rejected(svc: PlannerService) -> None:
    with pytest.raises(ValueError, match="track_key is required for project blocks"):
        set_day(svc, dblock("09:00", "10:00", kind="project", learning_track="Code"))


def test_project_time_is_not_filed_under_leetcode(
    svc: PlannerService, seeded: Session, clock: FakeClock
) -> None:
    TracksService(seeded).create_track(TrackCreate(key="projects", name="Projects", tier=2))
    view = set_day(
        svc, dblock("10:00", "11:00", "WiFi DSP project", kind="project", learning_track="Code")
    )
    started = svc.start_block(view.blocks[0].id)
    assert started.track_key == "projects"
    clock.advance(minutes=30)
    sessions = SessionsService(seeded)
    sessions.finish(
        started.session_id or 0, SessionFinish(focus_rating=4, outcome=SessionOutcome.DONE)
    )
    by_track = {t.track_key: t.minutes for t in sessions.today_summary(DAY).by_track}
    assert by_track == {"projects": 30}
    assert "leetcode" not in sessions.minutes_by_track(DAY, DAY)
