"""Pure service logic on a bare DB session: state machine, maths, day keys, summaries."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from backend.core.domain_events import DistractionLogged, SessionCompleted, SessionStarted
from backend.core.events import bus
from backend.core.prefs import PrefsService
from backend.core.types import PresetKind, SessionOutcome, SessionState
from backend.modules.sessions import schemas
from backend.modules.sessions.service import (
    SessionConflictError,
    SessionNotFoundError,
    SessionsService,
    SessionStateError,
    SessionValidationError,
)
from backend.modules.sessions.tests.conftest import (
    MONDAY_10,
    FakeClock,
    finish_payload,
    start_payload,
)


def _start(svc: SessionsService, **overrides: object) -> schemas.SessionOut:
    return svc.start(schemas.SessionStart.model_validate(start_payload(**overrides)))


def _finish(svc: SessionsService, session_id: int, **overrides: object) -> schemas.SessionOut:
    return svc.finish(session_id, schemas.SessionFinish.model_validate(finish_payload(**overrides)))


def _finished_session(
    svc: SessionsService,
    clock: FakeClock,
    *,
    track: str = "probability",
    minutes: int = 50,
    rating: int = 4,
    outcome: SessionOutcome = SessionOutcome.DONE,
    distractions: int = 0,
) -> schemas.SessionOut:
    """Start now, log `distractions`, run `minutes`, finish. Leaves the clock at the end."""
    out = _start(svc, track_key=track)
    for i in range(distractions):
        svc.log_distraction(out.id, schemas.DistractionCreate(note=f"distraction {i}"))
    clock.advance(minutes=minutes)
    return _finish(svc, out.id, focus_rating=rating, outcome=outcome.value)


# --- start -----------------------------------------------------------------------------


def test_start_defaults_fill_deepwork_preset_and_planned_minutes(
    db: Session, clock: FakeClock
) -> None:
    out = _start(SessionsService(db))
    assert out.state == SessionState.RUNNING
    assert out.preset == schemas.TimerPreset(
        kind=PresetKind.DEEPWORK, work_minutes=50, break_minutes=10
    )
    assert out.planned_minutes == 50
    assert out.started_at == MONDAY_10
    assert out.day_key == "2026-10-26"
    assert out.ended_at is None and out.paused_at is None and out.paused_seconds == 0
    assert out.actual_minutes is None and out.focus_rating is None and out.outcome is None
    assert out.interruptions == 0 and out.distractions == []


def test_start_pomodoro_uses_prefs_presets(db: Session, clock: FakeClock) -> None:
    PrefsService(db).set("presets", {"pomodoro": {"work": 20, "break": 4}})
    out = _start(SessionsService(db), preset={"kind": "pomodoro"})
    assert (out.preset.work_minutes, out.preset.break_minutes) == (20, 4)
    assert out.planned_minutes == 20


def test_start_explicit_preset_minutes_win_over_prefs(db: Session, clock: FakeClock) -> None:
    out = _start(SessionsService(db), preset={"kind": "pomodoro", "work_minutes": 30})
    assert (out.preset.work_minutes, out.preset.break_minutes) == (30, 5)


def test_start_free_run_has_no_planned_minutes_unless_given(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    free = _start(svc, preset={"kind": "free"})
    assert free.preset == schemas.TimerPreset(kind=PresetKind.FREE)
    assert free.planned_minutes is None
    _finish(svc, free.id)
    planned = _start(svc, preset={"kind": "free"}, planned_minutes=90, plan_block_id=7)
    assert planned.planned_minutes == 90
    assert planned.plan_block_id == 7


def test_double_start_raises_conflict_with_current_id(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    first = _start(svc)
    with pytest.raises(SessionConflictError) as exc:
        _start(svc, track_key="leetcode")
    assert exc.value.current_id == first.id
    assert str(first.id) in str(exc.value)
    svc.pause(first.id)
    with pytest.raises(SessionConflictError):  # paused still blocks
        _start(svc)


def test_start_allowed_again_after_finish(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    first = _start(svc)
    _finish(svc, first.id)
    second = _start(svc)
    assert second.id != first.id
    assert svc.current() is not None and svc.current().id == second.id  # type: ignore[union-attr]


# --- current / get / update --------------------------------------------------------------


def test_current_tracks_open_session_only(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    assert svc.current() is None
    out = _start(svc)
    assert svc.current() is not None and svc.current().id == out.id  # type: ignore[union-attr]
    svc.pause(out.id)
    assert svc.current() is not None and svc.current().state == SessionState.PAUSED  # type: ignore[union-attr]
    svc.resume(out.id)
    _finish(svc, out.id)
    assert svc.current() is None


def test_get_and_update_in_every_state(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    out = _start(svc)
    assert svc.get(out.id).intention == "Finish 10 problems"
    running = svc.update(out.id, schemas.SessionUpdate(intention="Finish 12 problems"))
    assert running.intention == "Finish 12 problems" and running.notes is None
    svc.pause(out.id)
    paused = svc.update(out.id, schemas.SessionUpdate(notes="hard set"))
    assert paused.notes == "hard set" and paused.intention == "Finish 12 problems"
    svc.resume(out.id)
    _finish(svc, out.id)
    finished = svc.update(out.id, schemas.SessionUpdate(notes=None))
    assert finished.notes is None and finished.state == SessionState.FINISHED
    assert svc.update(out.id, schemas.SessionUpdate()).intention == "Finish 12 problems"


# --- state machine -----------------------------------------------------------------------


def test_pause_and_resume_accumulate_paused_seconds(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    out = _start(svc)
    clock.advance(minutes=20)
    paused = svc.pause(out.id)
    assert paused.state == SessionState.PAUSED and paused.paused_at == clock.now
    clock.advance(minutes=5)
    resumed = svc.resume(out.id)
    assert resumed.state == SessionState.RUNNING
    assert resumed.paused_at is None and resumed.paused_seconds == 300
    clock.advance(minutes=10)
    svc.pause(out.id)
    clock.advance(seconds=90)
    assert svc.resume(out.id).paused_seconds == 390


def test_illegal_transitions_raise_state_error(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    out = _start(svc)
    with pytest.raises(SessionStateError):
        svc.resume(out.id)  # running → resume
    svc.pause(out.id)
    with pytest.raises(SessionStateError):
        svc.pause(out.id)  # paused → pause
    svc.resume(out.id)
    _finish(svc, out.id)
    for action in (svc.pause, svc.resume):
        with pytest.raises(SessionStateError):
            action(out.id)  # finished → pause/resume
    with pytest.raises(SessionStateError):
        _finish(svc, out.id)  # finished → finish


def test_unknown_id_raises_not_found_everywhere(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    with pytest.raises(SessionNotFoundError):
        svc.get(999)
    with pytest.raises(SessionNotFoundError):
        svc.update(999, schemas.SessionUpdate(notes="x"))
    with pytest.raises(SessionNotFoundError):
        svc.pause(999)
    with pytest.raises(SessionNotFoundError):
        svc.resume(999)
    with pytest.raises(SessionNotFoundError):
        svc.log_distraction(999, schemas.DistractionCreate(note="x"))
    with pytest.raises(SessionNotFoundError):
        _finish(svc, 999)
    with pytest.raises(SessionNotFoundError):
        svc.log_distraction_current(schemas.DistractionCreate(note="x"))


# --- finish maths ------------------------------------------------------------------------


def test_actual_minutes_excludes_pause(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    out = _start(svc)
    clock.advance(minutes=20)
    svc.pause(out.id)
    clock.advance(minutes=5)
    svc.resume(out.id)
    clock.advance(minutes=25)
    done = _finish(svc, out.id, focus_rating=5, outcome="partial", interruptions=2, notes="ok")
    assert done.state == SessionState.FINISHED
    assert done.ended_at == clock.now
    assert done.actual_minutes == 45  # 50 wall − 5 paused
    assert done.paused_seconds == 300
    assert (done.focus_rating, done.outcome, done.interruptions) == (5, SessionOutcome.PARTIAL, 2)
    assert done.notes == "ok"


def test_finish_from_paused_closes_the_open_pause(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    out = _start(svc)
    clock.advance(minutes=30)
    svc.pause(out.id)
    clock.advance(minutes=10)
    done = _finish(svc, out.id)
    assert done.paused_at is None
    assert done.paused_seconds == 600
    assert done.actual_minutes == 30


def test_actual_minutes_rounds_and_has_minimum_one(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    instant = _start(svc)
    assert _finish(svc, instant.id).actual_minutes == 1  # 0 s → min 1
    short = _start(svc)
    clock.advance(seconds=20)
    assert _finish(svc, short.id).actual_minutes == 1  # 0.33 min → 0 → min 1
    rounded = _start(svc)
    clock.advance(minutes=2, seconds=40)
    assert _finish(svc, rounded.id).actual_minutes == 3  # 2.67 → 3


def test_finish_with_explicit_ended_at(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    out = _start(svc)
    clock.advance(hours=3)  # forgot to stop the timer
    ended = datetime(2026, 10, 26, 10, 40, tzinfo=UTC)
    done = _finish(svc, out.id, ended_at=ended.isoformat())
    assert done.ended_at == ended and done.actual_minutes == 40
    naive = _start(svc)
    done2 = _finish(svc, naive.id, ended_at="2026-10-26T13:30:00")  # naive → UTC
    assert done2.ended_at == datetime(2026, 10, 26, 13, 30, tzinfo=UTC)
    assert done2.actual_minutes == 30


def test_finish_rejects_ended_at_before_started_at(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    out = _start(svc)
    with pytest.raises(SessionValidationError):
        _finish(svc, out.id, ended_at="2026-10-26T09:59:00+00:00")
    assert svc.get(out.id).state == SessionState.RUNNING  # untouched


def test_finish_paused_with_ended_at_before_pause_counts_no_pause(
    db: Session, clock: FakeClock
) -> None:
    svc = SessionsService(db)
    out = _start(svc)
    clock.advance(minutes=30)
    svc.pause(out.id)
    clock.advance(minutes=30)
    done = _finish(svc, out.id, ended_at="2026-10-26T10:20:00+00:00")
    assert done.paused_seconds == 0 and done.actual_minutes == 20


# --- day keys ----------------------------------------------------------------------------


def test_day_key_fixed_at_start_with_0400_rollover(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    clock.set(datetime(2026, 10, 27, 3, 59, tzinfo=UTC))  # 03:59 London (GMT)
    late = _start(svc)
    assert late.day_key == "2026-10-26"
    clock.set(datetime(2026, 10, 27, 4, 30, tzinfo=UTC))
    assert _finish(svc, late.id).day_key == "2026-10-26"  # fixed at start
    early = _start(svc)
    assert early.day_key == "2026-10-27"
    _finish(svc, early.id)
    clock.set(datetime(2026, 7, 6, 2, 30, tzinfo=UTC))  # 03:30 London (BST)
    assert _start(svc).day_key == "2026-07-05"


# --- summaries ---------------------------------------------------------------------------


def _seed_two_days(svc: SessionsService, clock: FakeClock) -> tuple[int, int]:
    """Yesterday: 1 session. Today: 3 finished + 1 running. Returns (today_open_id, yday_id)."""
    clock.set(datetime(2026, 10, 25, 12, 0, tzinfo=UTC))
    yesterday = _finished_session(svc, clock, track="probability", minutes=100, rating=5)
    clock.set(MONDAY_10)
    _finished_session(svc, clock, track="probability", minutes=50, rating=4, distractions=2)
    clock.advance(minutes=10)
    _finished_session(
        svc,
        clock,
        track="leetcode",
        minutes=30,
        rating=2,
        outcome=SessionOutcome.PARTIAL,
        distractions=1,
    )
    clock.advance(minutes=10)
    _finished_session(
        svc, clock, track="probability", minutes=20, rating=3, outcome=SessionOutcome.ABANDONED
    )
    clock.advance(minutes=10)
    running = _start(svc, track_key="dsp")
    svc.log_distraction(running.id, schemas.DistractionCreate(note="not counted yet"))
    return running.id, yesterday.id


def test_today_summary_maths(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    running_id, _ = _seed_two_days(svc, clock)
    summary = svc.today_summary("2026-10-26")
    assert summary.day_key == "2026-10-26"
    assert summary.focus_minutes == 100
    assert summary.sessions == 3
    assert [(t.track_key, t.minutes, t.sessions) for t in summary.by_track] == [
        ("probability", 70, 2),
        ("leetcode", 30, 1),
    ]
    assert summary.distractions == 3
    assert summary.avg_focus_rating == 3.0
    assert summary.current_session_id == running_id
    assert summary.target_minutes == 300


def test_today_summary_defaults_to_today_and_reads_target_pref(
    db: Session, clock: FakeClock
) -> None:
    svc = SessionsService(db)
    _seed_two_days(svc, clock)
    PrefsService(db).set("daily_focus_target_minutes", 240)
    summary = svc.today_summary()
    assert summary.day_key == "2026-10-26" and summary.focus_minutes == 100
    assert summary.target_minutes == 240
    yesterday = svc.today_summary("2026-10-25")
    assert (yesterday.focus_minutes, yesterday.sessions, yesterday.distractions) == (100, 1, 0)
    assert yesterday.avg_focus_rating == 5.0


def test_today_summary_empty_day(db: Session, clock: FakeClock) -> None:
    summary = SessionsService(db).today_summary("2026-01-01")
    assert summary.focus_minutes == 0 and summary.sessions == 0 and summary.by_track == []
    assert summary.distractions == 0 and summary.avg_focus_rating is None
    assert summary.current_session_id is None


def test_list_range_is_inclusive_and_includes_open_sessions(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    running_id, yesterday_id = _seed_two_days(svc, clock)
    today = svc.list_range("2026-10-26", "2026-10-26")
    assert len(today) == 4 and today[-1].id == running_id
    assert [s.started_at for s in today] == sorted(s.started_at for s in today)
    both = svc.list_range("2026-10-25", "2026-10-26")
    assert len(both) == 5 and both[0].id == yesterday_id
    assert both[1].distractions[0].note == "distraction 0" and len(both[1].distractions) == 2
    assert svc.list_range("2026-10-20", "2026-10-24") == []


def test_minutes_by_track_over_range(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    _seed_two_days(svc, clock)
    assert svc.minutes_by_track("2026-10-26", "2026-10-26") == {"probability": 70, "leetcode": 30}
    assert svc.minutes_by_track("2026-10-25", "2026-10-26") == {"probability": 170, "leetcode": 30}
    assert svc.minutes_by_track("2026-10-01", "2026-10-24") == {}


def test_focus_by_hour_dow_buckets(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    _finished_session(svc, clock, minutes=50, rating=4)  # Mon 10:00
    clock.set(datetime(2026, 10, 26, 10, 55, tzinfo=UTC))
    _finished_session(svc, clock, minutes=25, rating=2)  # Mon 10:55 → same cell
    clock.set(datetime(2026, 10, 26, 14, 0, tzinfo=UTC))
    _finished_session(svc, clock, minutes=30, rating=5)  # Mon 14:00
    clock.set(datetime(2026, 10, 27, 10, 0, tzinfo=UTC))
    _finished_session(svc, clock, minutes=40, rating=3)  # Tue 10:00
    clock.set(datetime(2026, 10, 27, 11, 0, tzinfo=UTC))
    _start(svc)  # running: excluded
    cells = svc.focus_by_hour_dow("2026-10-26", "2026-10-27")
    assert [(c.dow, c.hour, c.minutes, c.sessions, c.avg_rating) for c in cells] == [
        (0, 10, 75, 2, 3.0),
        (0, 14, 30, 1, 5.0),
        (1, 10, 40, 1, 3.0),
    ]
    assert svc.focus_by_hour_dow("2026-10-27", "2026-10-27") == cells[2:]


def test_focus_by_hour_dow_uses_local_hour(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    clock.set(datetime(2026, 7, 6, 9, 30, tzinfo=UTC))  # Monday 10:30 BST
    _finished_session(svc, clock, minutes=20, rating=4)
    cells = svc.focus_by_hour_dow("2026-07-06", "2026-07-06")
    assert [(c.dow, c.hour) for c in cells] == [(0, 10)]


# --- distractions --------------------------------------------------------------------------


def test_distraction_on_running_and_paused_keeps_timer(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    out = _start(svc)
    clock.advance(minutes=5)
    first = svc.log_distraction(out.id, schemas.DistractionCreate(note="phone"))
    assert first.session_id == out.id and first.at == clock.now and first.note == "phone"
    svc.pause(out.id)
    clock.advance(minutes=1)
    second = svc.log_distraction_current(schemas.DistractionCreate(note="email"))
    assert second.id != first.id
    after = svc.get(out.id)
    assert after.state == SessionState.PAUSED  # unchanged
    assert [d.note for d in after.distractions] == ["phone", "email"]
    svc.resume(out.id)
    clock.advance(minutes=4)
    assert _finish(svc, out.id).actual_minutes == 9  # 10 wall − 1 paused; distractions cost nothing


def test_distraction_on_finished_session_is_rejected(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    out = _start(svc)
    _finish(svc, out.id)
    with pytest.raises(SessionStateError):
        svc.log_distraction(out.id, schemas.DistractionCreate(note="x"))
    with pytest.raises(SessionNotFoundError):
        svc.log_distraction_current(schemas.DistractionCreate(note="x"))


# --- events ------------------------------------------------------------------------------


def test_events_published_after_commit(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    out = _start(svc, plan_block_id=42)
    svc.log_distraction(out.id, schemas.DistractionCreate(note="slack"))
    svc.log_distraction(out.id, schemas.DistractionCreate(note="news"))
    clock.advance(minutes=50)
    _finish(svc, out.id, focus_rating=3, outcome="partial", interruptions=1)

    assert [type(e) for e in bus.published] == [
        SessionStarted,
        DistractionLogged,
        DistractionLogged,
        SessionCompleted,
    ]
    started = bus.published[0]
    assert isinstance(started, SessionStarted)
    assert (started.session_id, started.track_key, started.day_key) == (
        out.id,
        "probability",
        "2026-10-26",
    )
    assert (started.plan_block_id, started.planned_minutes) == (42, 50)
    logged = bus.published[1]
    assert isinstance(logged, DistractionLogged)
    assert (logged.session_id, logged.track_key, logged.note) == (out.id, "probability", "slack")
    completed = bus.published[3]
    assert isinstance(completed, SessionCompleted)
    assert completed.session_id == out.id
    assert (completed.planned_minutes, completed.actual_minutes) == (50, 50)
    assert (completed.focus_rating, completed.outcome) == (3, SessionOutcome.PARTIAL)
    assert (completed.interruptions, completed.distractions) == (1, 2)
    assert completed.plan_block_id == 42 and completed.day_key == "2026-10-26"


def test_no_events_on_failed_or_neutral_operations(db: Session, clock: FakeClock) -> None:
    svc = SessionsService(db)
    out = _start(svc)
    bus.published.clear()
    with pytest.raises(SessionConflictError):
        _start(svc)
    svc.update(out.id, schemas.SessionUpdate(notes="n"))
    svc.pause(out.id)
    svc.resume(out.id)
    with pytest.raises(SessionValidationError):
        _finish(svc, out.id, ended_at="2026-10-26T09:00:00+00:00")
    assert bus.published == []
