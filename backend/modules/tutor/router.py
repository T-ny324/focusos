from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from backend.core.clock import DayKey
from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.modules.tutor import schemas
from backend.modules.tutor.service import (
    SessionStateError,
    TopicExistsError,
    TrackExistsError,
    TutorService,
)

router = APIRouter()
add_status_route(
    router,
    "tutor",
    "M2.5",
    implemented=True,
)

DayKeyQuery = Annotated[DayKey | None, Query(pattern=schemas.DAY_KEY_PATTERN)]


@contextmanager
def _http_errors() -> Iterator[None]:
    try:
        yield
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc.args[0])) from exc
    except (SessionStateError, TopicExistsError, TrackExistsError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _check_day(day: DayKey | None) -> DayKey | None:
    if day is not None:
        try:
            date.fromisoformat(day)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"invalid day key {day!r}") from exc
    return day


# --- tracks ---------------------------------------------------------------------------


@router.get("/tracks", response_model=list[schemas.TrackOut])
def list_tracks(session: SessionDep, include_archived: bool = False) -> list[schemas.TrackOut]:
    return TutorService(session).list_tracks(include_archived)


@router.post("/tracks", response_model=schemas.TrackOut, status_code=201)
def add_track(body: schemas.TrackCreate, session: SessionDep) -> schemas.TrackOut:
    with _http_errors():
        return TutorService(session).add_track(body)


@router.get("/tracks/{ref}", response_model=schemas.TrackOut)
def get_track(ref: str, session: SessionDep) -> schemas.TrackOut:
    with _http_errors():
        return TutorService(session).get_track(ref)


@router.patch("/tracks/{ref}", response_model=schemas.TrackOut)
def update_track(ref: str, body: schemas.TrackUpdate, session: SessionDep) -> schemas.TrackOut:
    with _http_errors():
        return TutorService(session).update_track(ref, body)


@router.post("/tracks/{ref}/archive", response_model=schemas.TrackOut)
def archive_track(ref: str, session: SessionDep) -> schemas.TrackOut:
    with _http_errors():
        return TutorService(session).archive_track(ref)


@router.post("/tracks/{ref}/restore", response_model=schemas.TrackOut)
def restore_track(ref: str, session: SessionDep) -> schemas.TrackOut:
    with _http_errors():
        return TutorService(session).restore_track(ref)


@router.get("/progress", response_model=schemas.ProgressOut)
def progress(session: SessionDep, include_archived: bool = False) -> schemas.ProgressOut:
    return TutorService(session).progress(include_archived)


# --- topics ---------------------------------------------------------------------------


@router.get("/topics", response_model=list[schemas.TopicOut])
def list_topics(
    session: SessionDep, track: str | None = None, include_archived: bool = False
) -> list[schemas.TopicOut]:
    with _http_errors():
        return TutorService(session).list_topics(track, include_archived)


@router.post("/topics", response_model=schemas.TopicOut, status_code=201)
def add_topic(body: schemas.TopicCreate, session: SessionDep) -> schemas.TopicOut:
    with _http_errors():
        return TutorService(session).add_topic(body.track, body.name)


# `{ref:path}`: topic names may contain "/" ("Conditional/Bayes", "Stack/queue").
@router.patch("/topics/{ref:path}", response_model=schemas.TopicOut)
def update_topic(ref: str, body: schemas.TopicUpdate, session: SessionDep) -> schemas.TopicOut:
    """`ref` is a topic id, or a name / slug / `track:slug`."""
    with _http_errors():
        return TutorService(session).update_topic(
            ref, name=body.name, active=body.active, sort_order=body.sort_order
        )


@router.post("/topics/{ref:path}/move", response_model=schemas.TopicOut)
def move_topic(ref: str, body: schemas.TopicMove, session: SessionDep) -> schemas.TopicOut:
    with _http_errors():
        return TutorService(session).move_topic(ref, body.track)


@router.post("/topics/{ref:path}/archive", response_model=schemas.TopicOut)
def archive_topic(ref: str, session: SessionDep) -> schemas.TopicOut:
    with _http_errors():
        return TutorService(session).archive_topic(ref)


@router.post("/topics/{ref:path}/restore", response_model=schemas.TopicOut)
def restore_topic(ref: str, session: SessionDep) -> schemas.TopicOut:
    with _http_errors():
        return TutorService(session).restore_topic(ref)


# --- sessions -------------------------------------------------------------------------


@router.post("/sessions", response_model=schemas.SessionOut, status_code=201)
def start_session(body: schemas.SessionStart, session: SessionDep) -> schemas.SessionOut:
    with _http_errors():
        return TutorService(session).start_session(body.mode, body.goal, body.plan_block_id)


@router.get("/sessions", response_model=list[schemas.SessionOut])
def recent_sessions(
    session: SessionDep, n: Annotated[int, Query(ge=1, le=200)] = 5
) -> list[schemas.SessionOut]:
    return TutorService(session).recent_sessions(n)


# `/sessions/current*` must be declared before the `{session_id}` routes.
@router.get("/sessions/current", response_model=schemas.SessionOut)
def current_session(session: SessionDep) -> schemas.SessionOut:
    """The one open session; 404 when none is open."""
    with _http_errors():
        return TutorService(session).current_session()


@router.post("/sessions/current/end", response_model=schemas.SessionOut)
def end_current_session(body: schemas.SessionEnd, session: SessionDep) -> schemas.SessionOut:
    """End the open session without knowing its id (409 when none is open)."""
    with _http_errors():
        return TutorService(session).end_session(
            None, body.gains, body.habits_observed, body.next_session_plan, body.block_status
        )


@router.get("/sessions/{session_id}", response_model=schemas.SessionOut)
def get_session(session_id: int, session: SessionDep) -> schemas.SessionOut:
    with _http_errors():
        return TutorService(session).get_session(session_id)


@router.post("/sessions/{session_id}/end", response_model=schemas.SessionOut)
def end_session(
    session_id: int, body: schemas.SessionEnd, session: SessionDep
) -> schemas.SessionOut:
    with _http_errors():
        return TutorService(session).end_session(
            session_id,
            body.gains,
            body.habits_observed,
            body.next_session_plan,
            body.block_status,
        )


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: int, session: SessionDep) -> None:
    """Delete an **empty** session (no attempts), e.g. a planning-only duplicate. 404 unknown;
    409 when it has attempts."""
    with _http_errors():
        TutorService(session).delete_session(session_id)


# --- attempts / mastery / tags / notes / import ---------------------------------------


@router.post("/attempts", response_model=schemas.AttemptOut, status_code=201)
def log_attempt(body: schemas.AttemptCreate, session: SessionDep) -> schemas.AttemptOut:
    with _http_errors():
        return TutorService(session).log_attempt(body)


@router.get("/attempts/due", response_model=list[schemas.DueItemOut])
def due_items(
    session: SessionDep, as_of: DayKeyQuery = None, include_archived: bool = False
) -> list[schemas.DueItemOut]:
    with _http_errors():
        return TutorService(session).due_items(_check_day(as_of), include_archived)


@router.get("/mastery", response_model=list[schemas.MasteryOut])
def mastery(session: SessionDep, include_archived: bool = False) -> list[schemas.MasteryOut]:
    return TutorService(session).mastery(include_archived)


@router.put("/mastery", response_model=schemas.MasteryOut)
def update_mastery(body: schemas.MasteryUpdate, session: SessionDep) -> schemas.MasteryOut:
    with _http_errors():
        return TutorService(session).update_mastery(body.topic, body.level, body.notes, body.track)


@router.get("/error-tags", response_model=schemas.ErrorTagCounts)
def error_tags(
    session: SessionDep,
    since: DayKeyQuery = None,
    last_n_sessions: Annotated[int | None, Query(ge=0)] = None,
    include_archived: bool = False,
) -> schemas.ErrorTagCounts:
    with _http_errors():
        return TutorService(session).error_tag_counts(
            _check_day(since), last_n_sessions, include_archived
        )


@router.get("/habit-notes", response_model=list[schemas.HabitNoteOut])
def habit_notes(session: SessionDep) -> list[schemas.HabitNoteOut]:
    return TutorService(session).habit_notes()


@router.post("/habit-notes", response_model=schemas.HabitNoteOut, status_code=201)
def add_habit_note(body: schemas.HabitNoteCreate, session: SessionDep) -> schemas.HabitNoteOut:
    with _http_errors():
        return TutorService(session).add_habit_note(body.text)


@router.post("/import", response_model=schemas.SessionOut, status_code=201)
def import_session(body: schemas.SessionImport, session: SessionDep) -> schemas.SessionOut:
    with _http_errors():
        return TutorService(session).import_session(body)
