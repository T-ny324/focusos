from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.modules.tracks import schemas
from backend.modules.tracks.service import (
    CurriculumItemNotFoundError,
    TrackAlreadyExistsError,
    TrackNotFoundError,
    TracksService,
)

router = APIRouter()
add_status_route(router, "tracks", "M1", implemented=True)


def _track_404(key: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"track {key!r} not found")


def _item_404(item_id: int) -> HTTPException:
    return HTTPException(status_code=404, detail=f"curriculum item {item_id} not found")


# --- tracks ---------------------------------------------------------------------


@router.get("", response_model=list[schemas.TrackOut])
def list_tracks(session: SessionDep, include_inactive: bool = False) -> list[schemas.TrackOut]:
    rows = TracksService(session).list_tracks(include_inactive=include_inactive)
    return [schemas.TrackOut.model_validate(r) for r in rows]


@router.post("", response_model=schemas.TrackOut, status_code=status.HTTP_201_CREATED)
def create_track(body: schemas.TrackCreate, session: SessionDep) -> schemas.TrackOut:
    try:
        return schemas.TrackOut.model_validate(TracksService(session).create_track(body))
    except TrackAlreadyExistsError as exc:
        raise HTTPException(status_code=409, detail=f"track {body.key!r} already exists") from exc


# --- curriculum progress (declared before /{key} so the literal path wins) -------


@router.get("/progress", response_model=list[schemas.TrackProgress])
def progress_summary(session: SessionDep) -> list[schemas.TrackProgress]:
    return TracksService(session).progress_summary()


# --- curriculum items -----------------------------------------------------------


@router.get("/items", response_model=list[schemas.CurriculumItemOut])
def list_items(
    session: SessionDep, track_key: str | None = None
) -> list[schemas.CurriculumItemOut]:
    try:
        return TracksService(session).list_items(track_key)
    except TrackNotFoundError as exc:
        raise _track_404(str(track_key)) from exc


@router.post(
    "/items", response_model=schemas.CurriculumItemOut, status_code=status.HTTP_201_CREATED
)
def create_item(
    body: schemas.CurriculumItemCreate, session: SessionDep
) -> schemas.CurriculumItemOut:
    try:
        return TracksService(session).create_item(body)
    except TrackNotFoundError as exc:
        raise _track_404(body.track_key) from exc


@router.patch("/items/{item_id}", response_model=schemas.CurriculumItemOut)
def update_item(
    item_id: int, body: schemas.CurriculumItemUpdate, session: SessionDep
) -> schemas.CurriculumItemOut:
    try:
        return TracksService(session).update_item(item_id, body)
    except CurriculumItemNotFoundError as exc:
        raise _item_404(item_id) from exc


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int, session: SessionDep) -> None:
    try:
        TracksService(session).delete_item(item_id)
    except CurriculumItemNotFoundError as exc:
        raise _item_404(item_id) from exc


@router.post("/items/{item_id}/progress", response_model=schemas.CurriculumItemOut)
def set_progress(
    item_id: int, body: schemas.CurriculumProgress, session: SessionDep
) -> schemas.CurriculumItemOut:
    try:
        return TracksService(session).set_progress(item_id, body)
    except CurriculumItemNotFoundError as exc:
        raise _item_404(item_id) from exc


# --- tracks (by key) ------------------------------------------------------------


@router.patch("/{key}", response_model=schemas.TrackOut)
def update_track(key: str, body: schemas.TrackUpdate, session: SessionDep) -> schemas.TrackOut:
    try:
        return schemas.TrackOut.model_validate(TracksService(session).update_track(key, body))
    except TrackNotFoundError as exc:
        raise _track_404(key) from exc


# M2 adds: GET/POST /projects, PATCH /projects/{id}, POST /projects/{id}/log
