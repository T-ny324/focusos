from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.modules.tracks import schemas
from backend.modules.tracks.service import (
    CurriculumItemNotFoundError,
    ProjectLogEntryNotFoundError,
    ProjectNotFoundError,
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


# --- projects (literal "/projects" paths never collide with "/{key}": PATCH only) ---


def _project_404(project_id: int) -> HTTPException:
    return HTTPException(status_code=404, detail=f"project {project_id} not found")


@router.get("/projects", response_model=list[schemas.ProjectOut])
def list_projects(
    session: SessionDep, track_key: str | None = None, include_done: bool = False
) -> list[schemas.ProjectOut]:
    try:
        return TracksService(session).list_projects(track_key, include_done)
    except TrackNotFoundError as exc:
        raise _track_404(str(track_key)) from exc


@router.post("/projects", response_model=schemas.ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(body: schemas.ProjectCreate, session: SessionDep) -> schemas.ProjectOut:
    try:
        return TracksService(session).create_project(body)
    except TrackNotFoundError as exc:
        raise _track_404(body.track_key) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/projects/{project_id}", response_model=schemas.ProjectOut)
def get_project(project_id: int, session: SessionDep) -> schemas.ProjectOut:
    try:
        return TracksService(session).get_project(project_id)
    except ProjectNotFoundError as exc:
        raise _project_404(project_id) from exc


@router.patch("/projects/{project_id}", response_model=schemas.ProjectOut)
def update_project(
    project_id: int, body: schemas.ProjectUpdate, session: SessionDep
) -> schemas.ProjectOut:
    try:
        return TracksService(session).update_project(project_id, body)
    except ProjectNotFoundError as exc:
        raise _project_404(project_id) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, session: SessionDep) -> None:
    try:
        TracksService(session).delete_project(project_id)
    except ProjectNotFoundError as exc:
        raise _project_404(project_id) from exc


@router.post(
    "/projects/{project_id}/log",
    response_model=schemas.ProjectLogOut,
    status_code=status.HTTP_201_CREATED,
)
def log_entry(
    project_id: int, body: schemas.ProjectLogCreate, session: SessionDep
) -> schemas.ProjectLogOut:
    try:
        return TracksService(session).log_entry(project_id, body)
    except ProjectNotFoundError as exc:
        raise _project_404(project_id) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/projects/{project_id}/log", response_model=list[schemas.ProjectLogOut])
def list_entries(
    project_id: int, session: SessionDep, limit: int = Query(default=50, ge=1, le=500)
) -> list[schemas.ProjectLogOut]:
    try:
        return TracksService(session).list_entries(project_id, limit)
    except ProjectNotFoundError as exc:
        raise _project_404(project_id) from exc


@router.delete("/projects/{project_id}/log/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_entry(project_id: int, entry_id: int, session: SessionDep) -> None:
    try:
        TracksService(session).delete_entry(project_id, entry_id)
    except ProjectLogEntryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
