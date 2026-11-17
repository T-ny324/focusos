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
from backend.modules.tutor.enums import TutorArea
from backend.modules.tutor.service import SessionStateError, TopicExistsError, TutorService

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
    except (SessionStateError, TopicExistsError) as exc:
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


def _area_param(area: str | None) -> TutorArea | None:
    if area is None:
        return None
    return schemas.TopicCreate(area=area, name="x").area


@router.get("/topics", response_model=list[schemas.TopicOut])
def list_topics(
    session: SessionDep, area: str | None = None, include_inactive: bool = False
) -> list[schemas.TopicOut]:
    with _http_errors():
        return TutorService(session).list_topics(_area_param(area), include_inactive)


@router.post("/topics", response_model=schemas.TopicOut, status_code=201)
def add_topic(body: schemas.TopicCreate, session: SessionDep) -> schemas.TopicOut:
    with _http_errors():
        return TutorService(session).add_topic(body.area, body.name)


@router.patch("/topics/{topic_id}", response_model=schemas.TopicOut)
def update_topic(topic_id: int, body: schemas.TopicUpdate, session: SessionDep) -> schemas.TopicOut:
    with _http_errors():
        return TutorService(session).update_topic(
            topic_id, name=body.name, active=body.active, sort_order=body.sort_order
        )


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


@router.post("/attempts", response_model=schemas.AttemptOut, status_code=201)
def log_attempt(body: schemas.AttemptCreate, session: SessionDep) -> schemas.AttemptOut:
    with _http_errors():
        return TutorService(session).log_attempt(body)


@router.get("/attempts/due", response_model=list[schemas.DueItemOut])
def due_items(session: SessionDep, as_of: DayKeyQuery = None) -> list[schemas.DueItemOut]:
    with _http_errors():
        return TutorService(session).due_items(_check_day(as_of))


@router.get("/mastery", response_model=list[schemas.MasteryOut])
def mastery(session: SessionDep) -> list[schemas.MasteryOut]:
    return TutorService(session).mastery()


@router.put("/mastery", response_model=schemas.MasteryOut)
def update_mastery(body: schemas.MasteryUpdate, session: SessionDep) -> schemas.MasteryOut:
    with _http_errors():
        return TutorService(session).update_mastery(body.area, body.topic, body.level, body.notes)


@router.get("/error-tags", response_model=schemas.ErrorTagCounts)
def error_tags(
    session: SessionDep,
    since: DayKeyQuery = None,
    last_n_sessions: Annotated[int | None, Query(ge=0)] = None,
) -> schemas.ErrorTagCounts:
    with _http_errors():
        return TutorService(session).error_tag_counts(_check_day(since), last_n_sessions)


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
