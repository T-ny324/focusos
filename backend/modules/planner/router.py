"""HTTP layer for the planner. Thin: query validation, service call, error mapping."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response

from backend.core.clock import DayKey, shift_day, today_key
from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.modules.planner import schemas
from backend.modules.planner.service import (
    BlockNotFoundError,
    BlockStateError,
    OverlapError,
    PlannerService,
    PlanNotFoundError,
    RevisionConflictError,
)
from backend.modules.sessions.service import SessionStateError
from backend.modules.tracks.service import TrackNotFoundError

router = APIRouter()
add_status_route(router, "planner", "M1", implemented=True)

DAY_KEY_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
DayKeyQuery = Annotated[DayKey | None, Query(pattern=DAY_KEY_PATTERN)]
STATS_DEFAULT_DAYS = 7


@contextmanager
def _http_errors() -> Iterator[None]:
    """Unknown plan/block/track → 404; wrong block state or a session already open → 409
    (stale revision and overlaps carry a structured detail); impossible input (end before start,
    bad day key, unknown topic slug or attempt id) → 422."""
    try:
        yield
    except (PlanNotFoundError, BlockNotFoundError, TrackNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RevisionConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "revision_mismatch",
                "message": str(exc),
                "current_revision": exc.current_revision,
                "plan": exc.current.model_dump(mode="json"),
            },
        ) from exc
    except OverlapError as exc:
        raise HTTPException(
            status_code=409, detail={"error": "overlap", "message": str(exc)}
        ) from exc
    except (BlockStateError, SessionStateError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/plan", response_model=schemas.PlanOut | None)
def get_plan(session: SessionDep, day_key: DayKeyQuery = None) -> schemas.PlanOut | None:
    """The day's plan, or null. `day_key` defaults to today."""
    with _http_errors():
        return PlannerService(session).get_plan(day_key)


@router.put("/plan", response_model=schemas.PlanOut)
def save_plan(body: schemas.PlanSave, session: SessionDep) -> schemas.PlanOut:
    """Upsert: blocks with an id are edited in place, others created; planned/skipped blocks left
    out are deleted. 404 unknown track or block id; 422 end_time not after start_time."""
    with _http_errors():
        return PlannerService(session).save_plan(body)


@router.delete("/plan", status_code=204)
def delete_plan(session: SessionDep, day_key: str | None = None) -> None:
    """Delete the day's plan and all its blocks. 404 no plan; 409 while a block is active."""
    with _http_errors():
        PlannerService(session).delete_plan(day_key)


@router.post("/plan/copy", response_model=schemas.PlanOut)
def copy_plan(body: schemas.PlanCopyRequest, session: SessionDep) -> schemas.PlanOut:
    """Copy one day's blocks into another day as fresh planned blocks. 404 when the source day
    has no plan; 422 when the days are the same."""
    with _http_errors():
        return PlannerService(session).copy_plan(body)


@router.get("/next", response_model=schemas.NextBlock)
def next_block(session: SessionDep, day_key: DayKeyQuery = None) -> schemas.NextBlock:
    """The 'Start next block' target: first planned block, with minutes until it starts."""
    with _http_errors():
        return PlannerService(session).next_block(day_key)


@router.post("/blocks/{block_id}/start", response_model=schemas.BlockOut)
def start_block(block_id: int, session: SessionDep) -> schemas.BlockOut:
    """Starts a focus session for the block. 409 if the block is not planned or a session is
    already open."""
    with _http_errors():
        return PlannerService(session).start_block(block_id)


@router.post("/blocks/{block_id}/skip", response_model=schemas.BlockOut)
def skip_block(block_id: int, body: schemas.SkipRequest, session: SessionDep) -> schemas.BlockOut:
    """Honest skip with a reason. 409 unless the block is planned."""
    with _http_errors():
        return PlannerService(session).skip_block(block_id, body)


@router.post("/blocks/{block_id}/smallest", response_model=schemas.BlockOut)
def smallest_next_action(
    block_id: int, body: schemas.SmallestNextAction, session: SessionDep
) -> schemas.BlockOut:
    """Insert the 2-minute version as a short block before the stuck one; returns the new block.
    `start_now` (default) also starts its session (409 if one is already open)."""
    with _http_errors():
        return PlannerService(session).smallest_next_action(block_id, body)


@router.get("/mvd", response_model=schemas.MvdStatus)
def mvd_status(session: SessionDep, day_key: DayKeyQuery = None) -> schemas.MvdStatus:
    """Minimum viable day from prefs `minimum_viable_day` vs today's real numbers."""
    with _http_errors():
        return PlannerService(session).mvd_status(day_key)


@router.get("/stats", response_model=schemas.CompletionStats)
def completion_stats(
    session: SessionDep, start: DayKeyQuery = None, end: DayKeyQuery = None
) -> schemas.CompletionStats:
    """Block completion over [start, end]; `end` defaults to today, `start` to the week ending
    there."""
    with _http_errors():
        end_key = end or today_key()
        start_key = start or shift_day(end_key, -(STATS_DEFAULT_DAYS - 1))
        return PlannerService(session).completion_stats(start_key, end_key)


@router.post("/generate", response_model=schemas.GenerateResult, status_code=201)
def generate_draft(
    body: schemas.GenerateRequest, response: Response, session: SessionDep
) -> schemas.GenerateResult:
    """Rule-based draft for the day. 201 for a new plan, 200 when `replace` regenerated one;
    409 when a plan exists (without `replace`) or the day is in progress; 422 bad window."""
    with _http_errors():
        service = PlannerService(session)
        existed = service.get_plan(body.day_key) is not None
        result = service.generate_draft(body)
        if existed:
            response.status_code = 200
        return result


# --- day plans (2026-11) ---------------------------------------------------------------


@router.get("/day", response_model=schemas.DayPlanView)
def get_day(session: SessionDep, day_key: DayKeyQuery = None) -> schemas.DayPlanView:
    """The day's plan with links, coverage and totals; `exists=false` (never 404) without one."""
    with _http_errors():
        return PlannerService(session).day_view(day_key)


@router.put("/day", response_model=schemas.DayPlanView)
def set_day(body: schemas.DayPlanSet, session: SessionDep) -> schemas.DayPlanView:
    """Idempotent replace of the day's planned blocks. 409 overlap with started/finished blocks or
    stale `expected_revision`; 422 validation; 404 unknown track."""
    with _http_errors():
        return PlannerService(session).set_day(body)


@router.get("/day/export", response_model=list[schemas.CalendarEvent])
def export_day(session: SessionDep, day_key: DayKeyQuery = None) -> list[schemas.CalendarEvent]:
    """One calendar event per work block (calendar-sync seam)."""
    with _http_errors():
        return PlannerService(session).export_day(day_key)


@router.post("/day/carry-over", response_model=schemas.CarryOverResult)
def carry_over(body: schemas.CarryOverRequest, session: SessionDep) -> schemas.CarryOverResult:
    """Move a day's unfinished work blocks to another day. 404 no source plan; 422 same day."""
    with _http_errors():
        return PlannerService(session).carry_over(body)


@router.get("/blocks/{block_id}", response_model=schemas.DayBlockOut)
def get_block(block_id: int, session: SessionDep) -> schemas.DayBlockOut:
    """One block as `GET /day` lists it (links resolved, window flags). 404 unknown."""
    with _http_errors():
        return PlannerService(session).get_block(block_id)


@router.patch("/blocks/{block_id}", response_model=schemas.DayBlockOut)
def update_block(
    block_id: int, body: schemas.BlockUpdate, session: SessionDep
) -> schemas.DayBlockOut:
    """Edit one block (status, notes, times, links); the response is the block re-read as
    `GET /day` serialises it. 409 overlap or illegal status change."""
    with _http_errors():
        return PlannerService(session).update_block(block_id, body)


@router.post("/blocks/{block_id}/move", response_model=schemas.MoveResult)
def move_block(block_id: int, body: schemas.BlockMove, session: SessionDep) -> schemas.MoveResult:
    """Copy the block to another day and mark the original moved. 409 not movable / no free
    slot; 422 same day or bad times."""
    with _http_errors():
        return PlannerService(session).move_block(block_id, body)
