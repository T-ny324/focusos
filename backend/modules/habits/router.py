from __future__ import annotations

from fastapi import APIRouter

from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.modules.habits import schemas
from backend.modules.habits.service import HabitsService

router = APIRouter()
add_status_route(router, "habits", "M1", implemented=False)


@router.get("", response_model=list[schemas.HabitOut])
def list_habits(session: SessionDep, include_inactive: bool = False) -> list[schemas.HabitOut]:
    rows = HabitsService(session).list_habits(include_inactive=include_inactive)
    return [schemas.HabitOut.model_validate(r) for r in rows]


# M1 adds: POST "", PATCH /{id}, DELETE /{id}, GET /today, POST /{id}/check, DELETE /{id}/check,
#          GET /streaks, GET /{id}/heatmap
