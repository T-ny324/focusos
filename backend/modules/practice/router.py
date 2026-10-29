"""HTTP surface of the practice module (mounted at /api/practice). Thin: validate, call, map."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response

from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.core.types import QuestionKind
from backend.modules.practice import schemas
from backend.modules.practice.service import (
    PracticeService,
    QuestionNotFoundError,
    ReviewItemNotFoundError,
)

router = APIRouter()
add_status_route(router, "practice", "M1", implemented=True)

# An empty string means "no bound" so the UI can send ?start=&end= literally.
DayKeyParam = Annotated[
    str | None, Query(pattern=r"^(\d{4}-\d{2}-\d{2})?$", description="YYYY-MM-DD")
]


def _not_found(exc: QuestionNotFoundError) -> HTTPException:
    return HTTPException(status_code=404, detail=str(exc))


# --- questions -------------------------------------------------------------------


@router.post("/questions", response_model=schemas.QuestionOut, status_code=201)
def create_question(body: schemas.QuestionCreate, session: SessionDep) -> schemas.QuestionOut:
    return PracticeService(session).log_question(body)


@router.get("/questions", response_model=list[schemas.QuestionOut])
def list_questions(
    session: SessionDep,
    start: DayKeyParam = None,
    end: DayKeyParam = None,
    kind: QuestionKind | None = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> list[schemas.QuestionOut]:
    return PracticeService(session).list_questions(
        start=start or None, end=end or None, kind=kind, limit=limit
    )


@router.put("/questions/{question_id}", response_model=schemas.QuestionOut)
def update_question(
    question_id: int, body: schemas.QuestionCreate, session: SessionDep
) -> schemas.QuestionOut:
    try:
        return PracticeService(session).update_question(question_id, body)
    except QuestionNotFoundError as exc:
        raise _not_found(exc) from exc


@router.delete("/questions/{question_id}", status_code=204)
def delete_question(question_id: int, session: SessionDep) -> None:
    try:
        PracticeService(session).delete_question(question_id)
    except QuestionNotFoundError as exc:
        raise _not_found(exc) from exc


# --- friction budget: log a question < 20 s ---------------------------------------------


@router.get("/quick-defaults", response_model=schemas.QuickDefaults)
def quick_defaults(session: SessionDep, kind: QuestionKind | None = None) -> schemas.QuickDefaults:
    return PracticeService(session).quick_defaults(kind)


@router.get("/tags", response_model=list[str])
def tags(
    session: SessionDep,
    prefix: str = "",
    kind: QuestionKind | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> list[str]:
    return PracticeService(session).tag_autocomplete(prefix, kind=kind, limit=limit)


# --- today / stats -----------------------------------------------------------------------


@router.get("/today", response_model=schemas.TodayPractice)
def today(session: SessionDep, day_key: DayKeyParam = None) -> schemas.TodayPractice:
    return PracticeService(session).today(day_key or None)


@router.get("/topics", response_model=list[schemas.TopicStat])
def topic_stats(
    session: SessionDep, start: DayKeyParam = None, end: DayKeyParam = None
) -> list[schemas.TopicStat]:
    return PracticeService(session).topic_stats(start=start or None, end=end or None)


@router.get("/trend", response_model=list[schemas.AccuracyTrendPoint])
def accuracy_trend(
    session: SessionDep, weeks: Annotated[int, Query(ge=1, le=104)] = 12
) -> list[schemas.AccuracyTrendPoint]:
    return PracticeService(session).accuracy_trend(weeks)


# --- M2: spaced-repetition queue ---------------------------------------------------------


@router.get("/reviews/due", response_model=list[schemas.ReviewItemOut])
def due_reviews(
    session: SessionDep,
    day_key: DayKeyParam = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> list[schemas.ReviewItemOut]:
    return PracticeService(session).due_reviews(day_key or None, limit)


@router.get("/reviews/summary", response_model=schemas.ReviewQueueSummary)
def review_summary(session: SessionDep) -> schemas.ReviewQueueSummary:
    return PracticeService(session).queue_summary()


@router.post("/reviews/{item_id}", response_model=schemas.ReviewItemOut)
def review(item_id: int, body: schemas.ReviewRequest, session: SessionDep) -> schemas.ReviewItemOut:
    try:
        return PracticeService(session).review(item_id, body)
    except ReviewItemNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/reviews/{item_id}", status_code=204)
def dequeue(item_id: int, session: SessionDep) -> None:
    try:
        PracticeService(session).dequeue(item_id)
    except ReviewItemNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/questions/{question_id}/enqueue", response_model=schemas.ReviewItemOut)
def enqueue(question_id: int, session: SessionDep, response: Response) -> schemas.ReviewItemOut:
    try:
        out, created = PracticeService(session).enqueue_with_flag(question_id)
    except QuestionNotFoundError as exc:
        raise _not_found(exc) from exc
    response.status_code = 201 if created else 200
    return out
