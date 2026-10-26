"""Sessions service — the module's public interface (focus timer + distraction log). M1.

Rules (see README):
- At most one session is *open* (running or paused). `start` raises SessionConflictError otherwise.
- pause: running → paused. resume: paused → running (the pause length is added to paused_seconds).
  finish: running|paused → finished (an open pause is closed at `ended_at`). update: any state.
- actual_minutes = round((ended_at − started_at − paused_seconds) / 60), minimum 1.
- day_key is fixed at start from started_at with the 04:00 rollover.
- Distractions need an open session and never touch the timer.
- Timed presets (pomodoro/deepwork) fill missing work/break minutes from prefs `presets`;
  planned_minutes defaults to the preset's work minutes (None for an open-ended free run).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.core.clock import DayKey, day_key_for, ensure_utc, local_hour_dow, now_utc
from backend.core.domain_events import DistractionLogged, SessionCompleted, SessionStarted
from backend.core.events import bus
from backend.core.prefs import PrefsService
from backend.core.types import PresetKind, SessionOutcome, SessionState
from backend.modules.sessions import schemas
from backend.modules.sessions.models import Distraction, FocusSession

OPEN_STATES: tuple[SessionState, ...] = (SessionState.RUNNING, SessionState.PAUSED)
DAILY_TARGET_PREF = "daily_focus_target_minutes"
DEFAULT_DAILY_TARGET_MINUTES = 300


class SessionsError(Exception):
    """Base class for errors raised by this service."""


class SessionNotFoundError(SessionsError):
    """Unknown session id, or no open session where one is required (→ 404)."""


class SessionStateError(SessionsError):
    """Illegal state transition (→ 409)."""


class SessionConflictError(SessionStateError):
    """`start` while another session is open; `current_id` is the one in the way (→ 409)."""

    def __init__(self, current_id: int, state: SessionState) -> None:
        super().__init__(f"session {current_id} is already {state.value}")
        self.current_id = current_id
        self.state = state


class SessionValidationError(SessionsError):
    """Input that is well-formed but impossible, e.g. ended_at before started_at (→ 422)."""


def _seconds_between(start: datetime, end: datetime) -> int:
    """Whole seconds from start to end, never negative."""
    return max(0, round((end - start).total_seconds()))


def _mean(values: list[int]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


def _int_or(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass
class _Bucket:
    minutes: int = 0
    sessions: int = 0
    ratings: list[int] = field(default_factory=list)


class SessionsService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- helpers -------------------------------------------------------------------
    def _row(self, session_id: int) -> FocusSession:
        row = self.session.get(FocusSession, session_id)
        if row is None:
            raise SessionNotFoundError(f"session {session_id} not found")
        return row

    def _open_row(self) -> FocusSession | None:
        stmt = (
            select(FocusSession)
            .where(FocusSession.state.in_(OPEN_STATES))
            .order_by(FocusSession.started_at.desc(), FocusSession.id.desc())
            .limit(1)
        )
        return self.session.scalars(stmt).first()

    @staticmethod
    def _out(row: FocusSession) -> schemas.SessionOut:
        return schemas.SessionOut.model_validate(row)

    def _resolve_preset(self, preset: schemas.TimerPreset) -> schemas.TimerPreset:
        """Timed presets fill missing work/break minutes from prefs; free-run stays as given."""
        if preset.kind == PresetKind.FREE or (
            preset.work_minutes is not None and preset.break_minutes is not None
        ):
            return preset
        defaults = PrefsService(self.session).preset(preset.kind.value)
        work = defaults.get("work") if preset.work_minutes is None else preset.work_minutes
        brk = defaults.get("break") if preset.break_minutes is None else preset.break_minutes
        return schemas.TimerPreset(kind=preset.kind, work_minutes=work, break_minutes=brk)

    def _distraction_count(self, session_ids: list[int]) -> int:
        if not session_ids:
            return 0
        stmt = (
            select(func.count())
            .select_from(Distraction)
            .where(Distraction.session_id.in_(session_ids))
        )
        return int(self.session.scalar(stmt) or 0)

    def _finished_in_range(self, start: DayKey, end: DayKey) -> list[FocusSession]:
        stmt = (
            select(FocusSession)
            .where(
                FocusSession.state == SessionState.FINISHED,
                FocusSession.day_key >= start,
                FocusSession.day_key <= end,
            )
            .order_by(FocusSession.started_at, FocusSession.id)
        )
        return list(self.session.scalars(stmt).all())

    # --- commands ------------------------------------------------------------------
    def start(self, data: schemas.SessionStart) -> schemas.SessionOut:
        """Start a session now. SessionConflictError if one is open. Publishes SessionStarted."""
        open_row = self._open_row()
        if open_row is not None:
            raise SessionConflictError(open_row.id, open_row.state)
        preset = self._resolve_preset(data.preset)
        now = now_utc()
        planned = data.planned_minutes if data.planned_minutes is not None else preset.work_minutes
        row = FocusSession(
            track_key=data.track_key,
            intention=data.intention,
            preset_kind=preset.kind,
            work_minutes=preset.work_minutes,
            break_minutes=preset.break_minutes,
            plan_block_id=data.plan_block_id,
            day_key=day_key_for(now),
            state=SessionState.RUNNING,
            started_at=now,
            planned_minutes=planned,
        )
        self.session.add(row)
        self.session.commit()
        bus.publish(
            SessionStarted(
                session_id=row.id,
                track_key=row.track_key,
                day_key=row.day_key,
                plan_block_id=row.plan_block_id,
                planned_minutes=row.planned_minutes,
            )
        )
        return self._out(row)

    def current(self) -> schemas.SessionOut | None:
        """The running/paused session, if any (survives tab close)."""
        row = self._open_row()
        return None if row is None else self._out(row)

    def get(self, session_id: int) -> schemas.SessionOut:
        return self._out(self._row(session_id))

    def update(self, session_id: int, data: schemas.SessionUpdate) -> schemas.SessionOut:
        """Edit intention/notes in any state. `notes: null` clears the notes."""
        row = self._row(session_id)
        changes = data.model_dump(exclude_unset=True)
        if changes.get("intention") is not None:
            row.intention = changes["intention"]
        if "notes" in changes:
            row.notes = changes["notes"]
        self.session.commit()
        return self._out(row)

    def pause(self, session_id: int) -> schemas.SessionOut:
        row = self._row(session_id)
        if row.state != SessionState.RUNNING:
            raise SessionStateError(f"session {row.id} is {row.state.value}, not running")
        row.paused_at = now_utc()
        row.state = SessionState.PAUSED
        self.session.commit()
        return self._out(row)

    def resume(self, session_id: int) -> schemas.SessionOut:
        row = self._row(session_id)
        if row.state != SessionState.PAUSED or row.paused_at is None:
            raise SessionStateError(f"session {row.id} is {row.state.value}, not paused")
        row.paused_seconds += _seconds_between(row.paused_at, now_utc())
        row.paused_at = None
        row.state = SessionState.RUNNING
        self.session.commit()
        return self._out(row)

    def log_distraction(
        self, session_id: int, data: schemas.DistractionCreate
    ) -> schemas.DistractionOut:
        """Does not stop the timer. Publishes DistractionLogged."""
        return self._log_distraction(self._row(session_id), data)

    def log_distraction_current(self, data: schemas.DistractionCreate) -> schemas.DistractionOut:
        """Same, on the open session (OS-level hotkeys). SessionNotFoundError when none is open."""
        row = self._open_row()
        if row is None:
            raise SessionNotFoundError("no running or paused session")
        return self._log_distraction(row, data)

    def _log_distraction(
        self, row: FocusSession, data: schemas.DistractionCreate
    ) -> schemas.DistractionOut:
        if not row.is_open:
            raise SessionStateError(
                f"session {row.id} is {row.state.value}; distractions need an open session"
            )
        distraction = Distraction(at=now_utc(), note=data.note.strip() or "distraction")
        row.distractions.append(distraction)
        self.session.commit()
        bus.publish(
            DistractionLogged(session_id=row.id, track_key=row.track_key, note=distraction.note)
        )
        return schemas.DistractionOut.model_validate(distraction)

    def finish(self, session_id: int, data: schemas.SessionFinish) -> schemas.SessionOut:
        """actual_minutes = wall time minus paused time. Publishes SessionCompleted."""
        row = self._row(session_id)
        if not row.is_open:
            raise SessionStateError(f"session {row.id} is already finished")
        ended_at = now_utc() if data.ended_at is None else ensure_utc(data.ended_at)
        if ended_at < row.started_at:
            raise SessionValidationError("ended_at must not be earlier than started_at")
        if row.paused_at is not None:  # close the open pause at the moment the session ended
            row.paused_seconds += _seconds_between(row.paused_at, ended_at)
            row.paused_at = None
        wall_seconds = (ended_at - row.started_at).total_seconds()
        row.actual_minutes = max(1, round((wall_seconds - row.paused_seconds) / 60))
        row.ended_at = ended_at
        if data.focus_rating is None and data.outcome != SessionOutcome.ABANDONED:
            raise SessionValidationError("focus_rating is required unless the outcome is abandoned")
        row.focus_rating = data.focus_rating
        row.outcome = data.outcome
        row.interruptions = data.interruptions
        if data.notes is not None:
            row.notes = data.notes
        row.state = SessionState.FINISHED
        self.session.commit()
        bus.publish(
            SessionCompleted(
                session_id=row.id,
                track_key=row.track_key,
                day_key=row.day_key,
                plan_block_id=row.plan_block_id,
                planned_minutes=row.planned_minutes,
                actual_minutes=row.actual_minutes,
                focus_rating=row.focus_rating,
                outcome=row.outcome,
                interruptions=row.interruptions,
                distractions=self._distraction_count([row.id]),
            )
        )
        return self._out(row)

    # --- queries -------------------------------------------------------------------
    def today_summary(self, day_key: DayKey | None = None) -> schemas.TodaySummary:
        """Finished sessions of the day. `target_minutes` comes from prefs (300 if unset)."""
        day = day_key or day_key_for(now_utc())
        finished = self._finished_in_range(day, day)
        by_track: dict[str, _Bucket] = {}
        for row in finished:
            bucket = by_track.setdefault(row.track_key, _Bucket())
            bucket.minutes += row.actual_minutes or 0
            bucket.sessions += 1
        ratings = [row.focus_rating for row in finished if row.focus_rating is not None]
        open_row = self._open_row()
        target = PrefsService(self.session).get(DAILY_TARGET_PREF, DEFAULT_DAILY_TARGET_MINUTES)
        return schemas.TodaySummary(
            day_key=day,
            focus_minutes=sum(b.minutes for b in by_track.values()),
            sessions=len(finished),
            by_track=[
                schemas.TrackMinutes(track_key=key, minutes=b.minutes, sessions=b.sessions)
                for key, b in sorted(
                    by_track.items(), key=lambda kv: (-kv[1].minutes, -kv[1].sessions, kv[0])
                )
            ],
            distractions=self._distraction_count([row.id for row in finished]),
            avg_focus_rating=_mean(ratings),
            current_session_id=None if open_row is None else open_row.id,
            target_minutes=_int_or(target, DEFAULT_DAILY_TARGET_MINUTES),
        )

    def list_range(self, start: DayKey, end: DayKey) -> list[schemas.SessionOut]:
        """Every session (any state) whose day_key is in [start, end], oldest first."""
        stmt = (
            select(FocusSession)
            .options(selectinload(FocusSession.distractions))
            .where(FocusSession.day_key >= start, FocusSession.day_key <= end)
            .order_by(FocusSession.started_at, FocusSession.id)
        )
        return [self._out(row) for row in self.session.scalars(stmt).all()]

    def by_track(self, start: DayKey, end: DayKey) -> list[schemas.TrackMinutes]:
        """Finished-session minutes and counts per track over [start, end], most minutes first.
        The Tracks page uses this for "focus this week" (module-progress logs are separate)."""
        minutes = func.coalesce(func.sum(FocusSession.actual_minutes), 0).label("minutes")
        count = func.count(FocusSession.id).label("sessions")
        stmt = (
            select(FocusSession.track_key, minutes, count)
            .where(
                FocusSession.state == SessionState.FINISHED,
                FocusSession.day_key >= start,
                FocusSession.day_key <= end,
            )
            .group_by(FocusSession.track_key)
            .order_by(minutes.desc(), FocusSession.track_key)
        )
        return [
            schemas.TrackMinutes(track_key=track_key, minutes=int(total or 0), sessions=int(n))
            for track_key, total, n in self.session.execute(stmt)
        ]

    def minutes_by_track(self, start: DayKey, end: DayKey) -> dict[str, int]:
        """Used by planner (weekly target progress) and review. Finished sessions only."""
        minutes = func.coalesce(func.sum(FocusSession.actual_minutes), 0).label("minutes")
        stmt = (
            select(FocusSession.track_key, minutes)
            .where(
                FocusSession.state == SessionState.FINISHED,
                FocusSession.day_key >= start,
                FocusSession.day_key <= end,
            )
            .group_by(FocusSession.track_key)
            .order_by(minutes.desc(), FocusSession.track_key)
        )
        return {track_key: int(total or 0) for track_key, total in self.session.execute(stmt)}

    def focus_by_hour_dow(self, start: DayKey, end: DayKey) -> list[schemas.HourDowCell]:
        """Used by profile for the focus-quality heatmap. Buckets finished sessions by the local
        (hour, weekday) of started_at; cells sorted by (dow, hour), empty cells omitted."""
        cells: dict[tuple[int, int], _Bucket] = {}
        for row in self._finished_in_range(start, end):
            hour, dow = local_hour_dow(row.started_at)
            bucket = cells.setdefault((dow, hour), _Bucket())
            bucket.minutes += row.actual_minutes or 0
            bucket.sessions += 1
            if row.focus_rating is not None:
                bucket.ratings.append(row.focus_rating)
        return [
            schemas.HourDowCell(
                dow=dow,
                hour=hour,
                minutes=bucket.minutes,
                sessions=bucket.sessions,
                avg_rating=_mean(bucket.ratings),
            )
            for (dow, hour), bucket in sorted(cells.items())
        ]
