from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response

from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.modules.profile import schemas
from backend.modules.profile.enums import SnapshotTrigger
from backend.modules.profile.service import (
    AttributeExistsError,
    AttributeLimitError,
    ProfileService,
)

router = APIRouter()
add_status_route(router, "profile", "M3", implemented=True)


@contextmanager
def _http_errors() -> Iterator[None]:
    try:
        yield
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc.args[0])) from exc
    except (AttributeExistsError, AttributeLimitError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/best-hours", response_model=schemas.BestHours)
def best_hours(session: SessionDep) -> schemas.BestHours:
    return ProfileService(session).best_hours()


# --- stats radar -------------------------------------------------------------------------


@router.get("/stats/current", response_model=schemas.StatsRadar)
def stats_current(session: SessionDep) -> schemas.StatsRadar:
    with _http_errors():
        return ProfileService(session).stats_current()


@router.get("/stats/attributes", response_model=list[schemas.StatAttributeOut])
def list_attributes(
    session: SessionDep, include_inactive: bool = False
) -> list[schemas.StatAttributeOut]:
    return ProfileService(session).list_attributes(include_inactive=include_inactive)


@router.post("/stats/attributes", response_model=schemas.StatAttributeOut, status_code=201)
def create_attribute(
    data: schemas.StatAttributeCreate, session: SessionDep
) -> schemas.StatAttributeOut:
    with _http_errors():
        return ProfileService(session).create_attribute(data)


@router.get("/stats/attributes/{key}", response_model=schemas.StatAttributeOut)
def get_attribute(key: str, session: SessionDep) -> schemas.StatAttributeOut:
    with _http_errors():
        return ProfileService(session).get_attribute(key)


@router.put("/stats/attributes/{key}", response_model=schemas.StatAttributeOut)
def update_attribute(
    key: str, data: schemas.StatAttributeUpdate, session: SessionDep
) -> schemas.StatAttributeOut:
    with _http_errors():
        return ProfileService(session).update_attribute(key, data)


@router.delete("/stats/attributes/{key}", status_code=204)
def delete_attribute(key: str, session: SessionDep) -> Response:
    with _http_errors():
        ProfileService(session).delete_attribute(key)
    return Response(status_code=204)


@router.get("/stats/snapshots", response_model=list[schemas.SnapshotSummary])
def list_snapshots(
    session: SessionDep, limit: Annotated[int, Query(ge=1, le=1000)] = 200
) -> list[schemas.SnapshotSummary]:
    return ProfileService(session).list_snapshots(limit)


@router.post("/stats/snapshots", response_model=schemas.SnapshotOut, status_code=201)
def create_snapshot(data: schemas.SnapshotCreate, session: SessionDep) -> schemas.SnapshotOut:
    with _http_errors():
        return ProfileService(session).take_snapshot(
            SnapshotTrigger.MANUAL, label=data.label, note=data.note
        )


@router.get("/stats/snapshots/{snapshot_id}", response_model=schemas.SnapshotOut)
def get_snapshot(snapshot_id: int, session: SessionDep) -> schemas.SnapshotOut:
    with _http_errors():
        return ProfileService(session).get_snapshot(snapshot_id)


@router.get("/stats/history", response_model=schemas.StatHistory)
def stats_history(session: SessionDep, attribute_key: str) -> schemas.StatHistory:
    with _http_errors():
        return ProfileService(session).history(attribute_key)


@router.get("/stats/track-history", response_model=schemas.TrackHistory)
def track_history(session: SessionDep, track: str) -> schemas.TrackHistory:
    """One learning track's progress across snapshots (oldest first) plus its live value."""
    with _http_errors():
        return ProfileService(session).track_history(track.strip().lower())


# M3 endpoints: GET /overview?weeks=, /daily?start=&end=, /heatmap, /estimation, /skips,
#               /avoided, /radar,
#               /trends, /manual; POST /manual/regenerate; POST /rebuild
