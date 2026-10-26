from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.modules.tracks import schemas
from backend.modules.tracks.service import TrackNotFoundError, TracksService

router = APIRouter()
add_status_route(router, "tracks", "M1", implemented=False)


@router.get("", response_model=list[schemas.TrackOut])
def list_tracks(session: SessionDep, include_inactive: bool = False) -> list[schemas.TrackOut]:
    rows = TracksService(session).list_tracks(include_inactive=include_inactive)
    return [schemas.TrackOut.model_validate(r) for r in rows]


@router.patch("/{key}", response_model=schemas.TrackOut)
def update_track(key: str, body: schemas.TrackUpdate, session: SessionDep) -> schemas.TrackOut:
    try:
        return schemas.TrackOut.model_validate(TracksService(session).update_track(key, body))
    except TrackNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"track {key!r} not found") from exc


# M1 adds: POST "", GET/POST /items, PATCH/DELETE /items/{id}, POST /items/{id}/progress,
#          GET /progress
# M2 adds: GET/POST /projects, PATCH /projects/{id}, POST /projects/{id}/log
