from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.core.clock import DayKey
from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.modules.review import schemas
from backend.modules.review.service import ReviewService

router = APIRouter()
add_status_route(router, "review", "M1", implemented=True)


def _unprocessable(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=422, detail=str(exc))


@router.get("/day", response_model=schemas.DayReviewOut)
def get_day(session: SessionDep, day_key: DayKey | None = None) -> schemas.DayReviewOut:
    try:
        return ReviewService(session).day_review(day_key)
    except ValueError as exc:
        raise _unprocessable(exc) from exc


@router.post("/day/morning", response_model=schemas.DayReviewOut)
def morning_plan(
    session: SessionDep, data: schemas.MorningPlanRequest, day_key: DayKey | None = None
) -> schemas.DayReviewOut:
    try:
        return ReviewService(session).morning_plan(data, day_key)
    except ValueError as exc:
        raise _unprocessable(exc) from exc


@router.post("/day/shutdown", response_model=schemas.DayReviewOut)
def shutdown(
    session: SessionDep, data: schemas.ShutdownRequest, day_key: DayKey | None = None
) -> schemas.DayReviewOut:
    try:
        return ReviewService(session).shutdown(data, day_key)
    except ValueError as exc:
        raise _unprocessable(exc) from exc


@router.get("/recent", response_model=list[schemas.DayReviewOut])
def recent(
    session: SessionDep, days: int = Query(default=14, ge=1, le=365)
) -> list[schemas.DayReviewOut]:
    return ReviewService(session).recent(days)


# M3 (not mounted yet):
#   GET  /week?week_key=        -> WeeklySummaryOut
#   POST /week/complete         WeeklyTargetsRequest -> WeeklyReviewOut
