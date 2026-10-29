from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.modules.braingym import schemas
from backend.modules.braingym.service import (
    AlgorithmNotFoundError,
    BraingymService,
    ChessEntryNotFoundError,
    SolveNotFoundError,
)

router = APIRouter()
add_status_route(router, "braingym", "M2", implemented=True)

Limit = Annotated[int, Query(ge=1, le=1000)]


@contextmanager
def _http_errors(what: str = "item", item_id: int | None = None) -> Iterator[None]:
    """Map service errors to HTTP: unknown id → 404, invalid chess entry → 422."""
    try:
        yield
    except (SolveNotFoundError, AlgorithmNotFoundError, ChessEntryNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=f"{what} {item_id} not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# --- solves (declare /solves/stats before any /solves/{id} route) ----------------


@router.post("/solves", response_model=schemas.SolveOut, status_code=201)
def log_solve(body: schemas.SolveCreate, session: SessionDep) -> schemas.SolveOut:
    return BraingymService(session).log_solve(body)


@router.get("/solves", response_model=list[schemas.SolveOut])
def list_solves(
    session: SessionDep, event: str = "333", limit: Limit = 100
) -> list[schemas.SolveOut]:
    return BraingymService(session).list_solves(event, limit)


@router.get("/solves/stats", response_model=schemas.SolveStats)
def solve_stats(session: SessionDep, event: str = "333") -> schemas.SolveStats:
    return BraingymService(session).solve_stats(event)


@router.patch("/solves/{solve_id}", response_model=schemas.SolveOut)
def set_penalty(
    solve_id: int, body: schemas.SolvePenaltyUpdate, session: SessionDep
) -> schemas.SolveOut:
    with _http_errors("solve", solve_id):
        return BraingymService(session).set_penalty(solve_id, body.penalty)


@router.delete("/solves/{solve_id}", status_code=204)
def delete_solve(solve_id: int, session: SessionDep) -> None:
    with _http_errors("solve", solve_id):
        BraingymService(session).delete_solve(solve_id)


# --- algorithms ---------------------------------------------------------------


@router.get("/algorithms", response_model=list[schemas.AlgorithmOut])
def list_algorithms(session: SessionDep) -> list[schemas.AlgorithmOut]:
    return BraingymService(session).list_algorithms()


@router.post("/algorithms", response_model=schemas.AlgorithmOut, status_code=201)
def create_algorithm(body: schemas.AlgorithmCreate, session: SessionDep) -> schemas.AlgorithmOut:
    return BraingymService(session).create_algorithm(body)


@router.put("/algorithms/{algorithm_id}", response_model=schemas.AlgorithmOut)
def update_algorithm(
    algorithm_id: int, body: schemas.AlgorithmCreate, session: SessionDep
) -> schemas.AlgorithmOut:
    with _http_errors("algorithm", algorithm_id):
        return BraingymService(session).update_algorithm(algorithm_id, body)


@router.delete("/algorithms/{algorithm_id}", status_code=204)
def delete_algorithm(algorithm_id: int, session: SessionDep) -> None:
    with _http_errors("algorithm", algorithm_id):
        BraingymService(session).delete_algorithm(algorithm_id)


# --- chess --------------------------------------------------------------------


@router.post("/chess", response_model=schemas.ChessEntryOut, status_code=201)
def log_chess(body: schemas.ChessEntryCreate, session: SessionDep) -> schemas.ChessEntryOut:
    with _http_errors():
        return BraingymService(session).log_chess(body)


@router.get("/chess", response_model=list[schemas.ChessEntryOut])
def list_chess(session: SessionDep, limit: Limit = 100) -> list[schemas.ChessEntryOut]:
    return BraingymService(session).list_chess(limit)


@router.get("/chess/summary", response_model=schemas.ChessSummary)
def chess_summary(session: SessionDep) -> schemas.ChessSummary:
    return BraingymService(session).chess_summary()


@router.delete("/chess/{entry_id}", status_code=204)
def delete_chess(entry_id: int, session: SessionDep) -> None:
    with _http_errors("chess entry", entry_id):
        BraingymService(session).delete_chess(entry_id)
