"""Tracks service — public interface. M0: list_tracks, get_track, update_track, seed."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.types import TrackKey
from backend.modules.tracks import schemas
from backend.modules.tracks.models import Track


class TrackNotFoundError(LookupError):
    pass


class TracksService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- M0 ---------------------------------------------------------------------
    def list_tracks(self, *, include_inactive: bool = False) -> list[Track]:
        stmt = select(Track).order_by(Track.tier, Track.sort_order, Track.key)
        if not include_inactive:
            stmt = stmt.where(Track.active.is_(True))
        return list(self.session.scalars(stmt).all())

    def get_track(self, key: TrackKey) -> Track:
        track = self.session.get(Track, key)
        if track is None:
            raise TrackNotFoundError(key)
        return track

    def create_track(self, data: schemas.TrackCreate) -> Track:
        track = Track(**data.model_dump())
        self.session.add(track)
        self.session.commit()
        return track

    def update_track(self, key: TrackKey, data: schemas.TrackUpdate) -> Track:
        track = self.get_track(key)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(track, field, value)
        self.session.commit()
        return track

    def weights(self) -> dict[TrackKey, float]:
        return {t.key: t.weight for t in self.list_tracks()}

    # --- M1: curriculum (TradingInterview modules first) ---------------------------
    def list_items(self, track_key: TrackKey | None = None) -> list[schemas.CurriculumItemOut]:
        raise NotImplementedError("tracks.list_items: M1")

    def create_item(self, data: schemas.CurriculumItemCreate) -> schemas.CurriculumItemOut:
        raise NotImplementedError("tracks.create_item: M1")

    def update_item(
        self, item_id: int, data: schemas.CurriculumItemUpdate
    ) -> schemas.CurriculumItemOut:
        raise NotImplementedError("tracks.update_item: M1")

    def delete_item(self, item_id: int) -> None:
        raise NotImplementedError("tracks.delete_item: M1")

    def set_progress(
        self, item_id: int, data: schemas.CurriculumProgress
    ) -> schemas.CurriculumItemOut:
        """Publishes CurriculumItemUpdated. 100% marks the item done."""
        raise NotImplementedError("tracks.set_progress: M1")

    def progress_summary(self) -> list[schemas.TrackProgress]:
        raise NotImplementedError("tracks.progress_summary: M1")

    # --- M2: projects ----------------------------------------------------------------
    def list_projects(self, track_key: TrackKey | None = None) -> list[schemas.ProjectOut]:
        raise NotImplementedError("tracks.list_projects: M2")

    def create_project(self, data: schemas.ProjectCreate) -> schemas.ProjectOut:
        raise NotImplementedError("tracks.create_project: M2")

    def update_project(self, project_id: int, data: schemas.ProjectUpdate) -> schemas.ProjectOut:
        raise NotImplementedError("tracks.update_project: M2")

    def log_entry(self, project_id: int, data: schemas.ProjectLogCreate) -> schemas.ProjectLogOut:
        """Publishes ProjectLogged."""
        raise NotImplementedError("tracks.log_entry: M2")


def seed(session: Session, data: dict[str, Any]) -> int:
    existing = {t.key for t in session.scalars(select(Track)).all()}
    inserted = 0
    for i, item in enumerate(data.get("items", [])):
        payload = schemas.TrackCreate(**{"sort_order": i, **item})
        if payload.key in existing:
            continue
        session.add(Track(**payload.model_dump()))
        inserted += 1
    session.commit()
    return inserted
