from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from backend.core.clock import DayKey
from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.core.types import ApplicationStage
from backend.modules.applications import schemas
from backend.modules.applications.service import ApplicationNotFoundError, ApplicationsService

router = APIRouter()
add_status_route(router, "applications", "M2", implemented=True)

DayKeyQuery = Annotated[DayKey | None, Query(pattern=schemas.DAY_KEY_PATTERN)]


@contextmanager
def _http_errors(application_id: int | None = None) -> Iterator[None]:
    try:
        yield
    except ApplicationNotFoundError as exc:
        raise HTTPException(
            status_code=404, detail=f"application {application_id} not found"
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("", response_model=list[schemas.ApplicationOut])
def list_applications(
    session: SessionDep, stage: ApplicationStage | None = None, active_only: bool = True
) -> list[schemas.ApplicationOut]:
    return ApplicationsService(session).list_applications(stage=stage, active_only=active_only)


@router.post("", response_model=schemas.ApplicationOut, status_code=201)
def create_application(
    body: schemas.ApplicationCreate, session: SessionDep
) -> schemas.ApplicationOut:
    with _http_errors():
        return ApplicationsService(session).create(body)


@router.get("/summary", response_model=schemas.PipelineSummary)
def summary(session: SessionDep, day_key: DayKeyQuery = None) -> schemas.PipelineSummary:
    with _http_errors():
        return ApplicationsService(session).summary(day_key)


@router.get("/deadlines", response_model=list[schemas.ApplicationOut])
def deadlines(
    session: SessionDep, days: Annotated[int, Query(ge=0, le=365)] = 7
) -> list[schemas.ApplicationOut]:
    return ApplicationsService(session).deadlines(days)


@router.get("/{application_id}", response_model=schemas.ApplicationOut)
def get_application(application_id: int, session: SessionDep) -> schemas.ApplicationOut:
    with _http_errors(application_id):
        return ApplicationsService(session).get(application_id)


@router.patch("/{application_id}", response_model=schemas.ApplicationOut)
def update_application(
    application_id: int, body: schemas.ApplicationUpdate, session: SessionDep
) -> schemas.ApplicationOut:
    with _http_errors(application_id):
        return ApplicationsService(session).update(application_id, body)


@router.delete("/{application_id}", status_code=204)
def delete_application(application_id: int, session: SessionDep) -> None:
    with _http_errors(application_id):
        ApplicationsService(session).delete(application_id)
