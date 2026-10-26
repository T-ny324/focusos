"""Sessions service — public interface. Implemented in M1."""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.core.clock import DayKey
from backend.modules.sessions import schemas


class SessionsService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def start(self, data: schemas.SessionStart) -> schemas.SessionOut:
        """Start a session now. 409 if one is already running. Publishes SessionStarted."""
        raise NotImplementedError("sessions.start: M1")

    def current(self) -> schemas.SessionOut | None:
        """The running/paused session, if any (survives tab close)."""
        raise NotImplementedError("sessions.current: M1")

    def get(self, session_id: int) -> schemas.SessionOut:
        raise NotImplementedError("sessions.get: M1")

    def update(self, session_id: int, data: schemas.SessionUpdate) -> schemas.SessionOut:
        raise NotImplementedError("sessions.update: M1")

    def pause(self, session_id: int) -> schemas.SessionOut:
        raise NotImplementedError("sessions.pause: M1")

    def resume(self, session_id: int) -> schemas.SessionOut:
        raise NotImplementedError("sessions.resume: M1")

    def log_distraction(
        self, session_id: int, data: schemas.DistractionCreate
    ) -> schemas.DistractionOut:
        """Does not stop the timer. Publishes DistractionLogged."""
        raise NotImplementedError("sessions.log_distraction: M1")

    def finish(self, session_id: int, data: schemas.SessionFinish) -> schemas.SessionOut:
        """actual_minutes = wall time minus paused time. Publishes SessionCompleted."""
        raise NotImplementedError("sessions.finish: M1")

    def today_summary(self, day_key: DayKey | None = None) -> schemas.TodaySummary:
        raise NotImplementedError("sessions.today_summary: M1")

    def list_range(self, start: DayKey, end: DayKey) -> list[schemas.SessionOut]:
        raise NotImplementedError("sessions.list_range: M1")

    def minutes_by_track(self, start: DayKey, end: DayKey) -> dict[str, int]:
        """Used by planner (weekly target progress) and review."""
        raise NotImplementedError("sessions.minutes_by_track: M1")

    def focus_by_hour_dow(self, start: DayKey, end: DayKey) -> list[schemas.HourDowCell]:
        """Used by profile for the focus-quality heatmap."""
        raise NotImplementedError("sessions.focus_by_hour_dow: M1")
