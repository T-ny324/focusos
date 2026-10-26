from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from backend.core.clock import DayKey
from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.modules.habits import schemas
from backend.modules.habits.service import HabitConflictError, HabitNotFoundError, HabitsService

router = APIRouter()
add_status_route(router, "habits", "M1", implemented=True)

DayKeyQuery = Annotated[DayKey | None, Query(pattern=schemas.DAY_KEY_PATTERN)]


@contextmanager
def _http_errors(habit_id: int | None = None) -> Iterator[None]:
    """Map service errors to HTTP: unknown id → 404, duplicate name → 409, bad day → 422."""
    try:
        yield
    except HabitNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"habit {habit_id} not found") from exc
    except HabitConflictError as exc:
        raise HTTPException(
            status_code=409, detail=f"a habit named {exc.args[0]!r} already exists"
        ) from exc
    except ValueError as exc:  # malformed day_key
        raise HTTPException(status_code=422, detail=f"invalid day_key: {exc}") from exc


@router.get("", response_model=list[schemas.HabitOut])
def list_habits(session: SessionDep, include_inactive: bool = False) -> list[schemas.HabitOut]:
    rows = HabitsService(session).list_habits(include_inactive=include_inactive)
    return [schemas.HabitOut.model_validate(r) for r in rows]


@router.post("", response_model=schemas.HabitOut, status_code=201)
def create_habit(body: schemas.HabitCreate, session: SessionDep) -> schemas.HabitOut:
    with _http_errors():
        return schemas.HabitOut.model_validate(HabitsService(session).create(body))


@router.get("/today", response_model=schemas.HabitsToday)
def today(session: SessionDep, day_key: DayKeyQuery = None) -> schemas.HabitsToday:
    with _http_errors():
        return HabitsService(session).today(day_key)


@router.get("/streaks", response_model=list[schemas.StreakInfo])
def streaks(session: SessionDep) -> list[schemas.StreakInfo]:
    return HabitsService(session).streaks()


@router.patch("/{habit_id}", response_model=schemas.HabitOut)
def update_habit(habit_id: int, body: schemas.HabitUpdate, session: SessionDep) -> schemas.HabitOut:
    with _http_errors(habit_id):
        return schemas.HabitOut.model_validate(HabitsService(session).update(habit_id, body))


@router.delete("/{habit_id}", status_code=204)
def archive_habit(habit_id: int, session: SessionDep) -> None:
    """Archive (soft delete): the habit disappears from the list and Today; history is kept."""
    with _http_errors(habit_id):
        HabitsService(session).archive(habit_id)


@router.post("/{habit_id}/check", response_model=schemas.HabitTodayItem)
def check_habit(
    habit_id: int, session: SessionDep, body: schemas.CheckRequest | None = None
) -> schemas.HabitTodayItem:
    """Idempotent. Body is optional; `day_key` defaults to today."""
    with _http_errors(habit_id):
        return HabitsService(session).check(habit_id, body.day_key if body else None)


@router.delete("/{habit_id}/check", response_model=schemas.HabitTodayItem)
def uncheck_habit(
    habit_id: int, session: SessionDep, day_key: DayKeyQuery = None
) -> schemas.HabitTodayItem:
    """No-op (200) when the day was not checked."""
    with _http_errors(habit_id):
        return HabitsService(session).uncheck(habit_id, day_key)


@router.get("/{habit_id}/heatmap", response_model=schemas.HabitHeatmap)
def heatmap(
    habit_id: int, session: SessionDep, weeks: Annotated[int, Query(ge=1, le=104)] = 26
) -> schemas.HabitHeatmap:
    with _http_errors(habit_id):
        return HabitsService(session).heatmap(habit_id, weeks)
