"""HTTP layer for the sessions module. Thin: query validation, service call, error mapping."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from backend.core.clock import DayKey, parse_day_key, shift_day, today_key
from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.modules.sessions import schemas
from backend.modules.sessions.service import (
    SessionNotFoundError,
    SessionsService,
    SessionStateError,
    SessionValidationError,
)

router = APIRouter()
add_status_route(router, "sessions", "M1", implemented=True)

DAY_KEY_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
DayKeyQuery = Annotated[DayKey | None, Query(pattern=DAY_KEY_PATTERN)]
HEATMAP_DEFAULT_DAYS = 28  # four full weeks: every weekday appears equally often


@contextmanager
def _http_errors() -> Iterator[None]:
    """Unknown id / nothing open → 404; illegal transition or a session already open → 409
    (the message names the open session's id); impossible input → 422."""
    try:
        yield
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SessionStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SessionValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _day(value: DayKey | None, default: DayKey, name: str) -> DayKey:
    """A valid calendar day (the pattern alone lets 2026-13-45 through), or the default."""
    if value is None:
        return default
    try:
        return parse_day_key(value).isoformat()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"{name}: {exc}") from exc


def _range(start: DayKey | None, end: DayKey | None, *, days: int = 1) -> tuple[DayKey, DayKey]:
    """Inclusive [start, end]; end defaults to today, start to `days` ending at end."""
    end_key = _day(end, today_key(), "end")
    start_key = _day(start, shift_day(end_key, -(days - 1)), "start")
    if start_key > end_key:
        raise HTTPException(status_code=422, detail="start must not be after end")
    return start_key, end_key


# Static paths first so "current", "today" and "heatmap" never reach /{session_id}.


@router.post("", response_model=schemas.SessionOut, status_code=201)
def start_session(body: schemas.SessionStart, session: SessionDep) -> schemas.SessionOut:
    """409 when a session is already running or paused."""
    with _http_errors():
        return SessionsService(session).start(body)


@router.get("", response_model=list[schemas.SessionOut])
def list_sessions(
    session: SessionDep, start: DayKeyQuery = None, end: DayKeyQuery = None
) -> list[schemas.SessionOut]:
    """Sessions whose day_key is in [start, end] (inclusive). Both default to today."""
    start_key, end_key = _range(start, end)
    return SessionsService(session).list_range(start_key, end_key)


@router.get("/current", response_model=schemas.SessionOut | None)
def current_session(session: SessionDep) -> schemas.SessionOut | None:
    """The running/paused session, or null."""
    return SessionsService(session).current()


@router.post("/current/distractions", response_model=schemas.DistractionOut, status_code=201)
def log_distraction_current(
    body: schemas.DistractionCreate, session: SessionDep
) -> schemas.DistractionOut:
    """For OS-level hotkeys (Raycast/Shortcuts). 404 when nothing is running."""
    with _http_errors():
        return SessionsService(session).log_distraction_current(body)


@router.get("/today", response_model=schemas.TodaySummary)
def today_summary(session: SessionDep, day_key: DayKeyQuery = None) -> schemas.TodaySummary:
    return SessionsService(session).today_summary(_day(day_key, today_key(), "day_key"))


@router.get("/by-track", response_model=list[schemas.TrackMinutes])
def by_track(
    session: SessionDep, start: DayKeyQuery = None, end: DayKeyQuery = None
) -> list[schemas.TrackMinutes]:
    """Finished-session minutes per track over [start, end] (inclusive; both default to today)."""
    start_key, end_key = _range(start, end)
    return SessionsService(session).by_track(start_key, end_key)


@router.get("/heatmap", response_model=list[schemas.HourDowCell])
def heatmap(
    session: SessionDep, start: DayKeyQuery = None, end: DayKeyQuery = None
) -> list[schemas.HourDowCell]:
    """Finished sessions bucketed by local (weekday, hour). Defaults to the last 28 days."""
    start_key, end_key = _range(start, end, days=HEATMAP_DEFAULT_DAYS)
    return SessionsService(session).focus_by_hour_dow(start_key, end_key)


@router.get("/{session_id}", response_model=schemas.SessionOut)
def get_session(session_id: int, session: SessionDep) -> schemas.SessionOut:
    with _http_errors():
        return SessionsService(session).get(session_id)


@router.patch("/{session_id}", response_model=schemas.SessionOut)
def update_session(
    session_id: int, body: schemas.SessionUpdate, session: SessionDep
) -> schemas.SessionOut:
    """Edit intention/notes in any state."""
    with _http_errors():
        return SessionsService(session).update(session_id, body)


@router.post("/{session_id}/pause", response_model=schemas.SessionOut)
def pause_session(session_id: int, session: SessionDep) -> schemas.SessionOut:
    with _http_errors():
        return SessionsService(session).pause(session_id)


@router.post("/{session_id}/resume", response_model=schemas.SessionOut)
def resume_session(session_id: int, session: SessionDep) -> schemas.SessionOut:
    with _http_errors():
        return SessionsService(session).resume(session_id)


@router.post("/{session_id}/distractions", response_model=schemas.DistractionOut, status_code=201)
def log_distraction(
    session_id: int, body: schemas.DistractionCreate, session: SessionDep
) -> schemas.DistractionOut:
    """The timer keeps running. 409 unless the session is running or paused."""
    with _http_errors():
        return SessionsService(session).log_distraction(session_id, body)


@router.post("/{session_id}/finish", response_model=schemas.SessionOut)
def finish_session(
    session_id: int, body: schemas.SessionFinish, session: SessionDep
) -> schemas.SessionOut:
    """From running or paused. `ended_at` defaults to now; 422 if before started_at."""
    with _http_errors():
        return SessionsService(session).finish(session_id, body)
