"""Tracks service — public interface.

M0: list_tracks, get_track, update_track, seed.
M1: create_track, curriculum items (list/create/update/delete/set_progress/progress_summary).
M2: projects (NotImplemented).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from backend.core.clock import now_utc, today_key, week_bounds, week_key_for
from backend.core.domain_events import CurriculumItemUpdated
from backend.core.events import bus
from backend.core.types import ItemStatus, TrackKey
from backend.modules.tracks import schemas
from backend.modules.tracks.models import CurriculumItem, CurriculumProgressLog, Track


class TrackNotFoundError(LookupError):
    pass


class TrackAlreadyExistsError(ValueError):
    pass


class CurriculumItemNotFoundError(LookupError):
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
        if self.session.get(Track, data.key) is not None:
            raise TrackAlreadyExistsError(data.key)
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
    def _get_item(self, item_id: int) -> CurriculumItem:
        item = self.session.get(CurriculumItem, item_id)
        if item is None:
            raise CurriculumItemNotFoundError(item_id)
        return item

    def list_items(self, track_key: TrackKey | None = None) -> list[schemas.CurriculumItemOut]:
        stmt = select(CurriculumItem).order_by(
            CurriculumItem.track_key, CurriculumItem.order, CurriculumItem.id
        )
        if track_key is not None:
            self.get_track(track_key)
            stmt = stmt.where(CurriculumItem.track_key == track_key)
        rows = self.session.scalars(stmt).all()
        return [schemas.CurriculumItemOut.model_validate(r) for r in rows]

    def create_item(self, data: schemas.CurriculumItemCreate) -> schemas.CurriculumItemOut:
        self.get_track(data.track_key)
        now = now_utc()
        item = CurriculumItem(**data.model_dump(), created_at=now, updated_at=now)
        self.session.add(item)
        self.session.commit()
        return schemas.CurriculumItemOut.model_validate(item)

    def update_item(
        self, item_id: int, data: schemas.CurriculumItemUpdate
    ) -> schemas.CurriculumItemOut:
        """Partial update. `status=done` stamps completed_at (and lifts pct to 100);
        `status=todo|in_progress` clears completed_at. Publishes nothing."""
        item = self._get_item(item_id)
        changes = data.model_dump(exclude_unset=True)
        status = changes.pop("status", None)
        for field, value in changes.items():
            setattr(item, field, value)
        now = now_utc()
        if status is not None:
            item.status = status
            if status == ItemStatus.DONE:
                if item.completed_at is None:
                    item.completed_at = now
                item.progress_pct = max(item.progress_pct, 100)
            else:
                item.completed_at = None
        item.updated_at = now
        self.session.commit()
        return schemas.CurriculumItemOut.model_validate(item)

    def delete_item(self, item_id: int) -> None:
        item = self._get_item(item_id)
        self.session.delete(item)
        self.session.commit()

    def set_progress(
        self, item_id: int, data: schemas.CurriculumProgress
    ) -> schemas.CurriculumItemOut:
        """Manual progress: pct replaces, minutes accumulate, notes append as `[day] text`.
        One CurriculumProgressLog row per call. Publishes CurriculumItemUpdated after commit.
        100% marks the item done (completed_at set once); 1–99% → in_progress; 0% leaves the
        status alone unless the item was done, in which case it goes back to todo."""
        item = self._get_item(item_id)
        now = now_utc()
        day = today_key()
        pct = data.progress_pct
        note = data.notes.strip() if data.notes else None

        item.progress_pct = pct
        item.time_spent_minutes += data.minutes_added
        if note:
            line = f"[{day}] {note}"
            item.notes = line if not item.notes else f"{item.notes.rstrip()}\n{line}"

        if pct >= 100:
            item.status = ItemStatus.DONE
            if item.completed_at is None:
                item.completed_at = now
        elif pct > 0:
            item.status = ItemStatus.IN_PROGRESS
            item.completed_at = None
        elif item.status == ItemStatus.DONE:
            item.status = ItemStatus.TODO
            item.completed_at = None
        item.updated_at = now

        self.session.add(
            CurriculumProgressLog(
                item_id=item.id,
                day_key=day,
                minutes_added=data.minutes_added,
                pct_after=pct,
                note=note,
                created_at=now,
            )
        )
        self.session.commit()
        bus.publish(
            CurriculumItemUpdated(
                item_id=item.id,
                track_key=item.track_key,
                progress_pct=pct,
                minutes_added=data.minutes_added,
                completed=pct >= 100,
                day_key=day,
            )
        )
        return schemas.CurriculumItemOut.model_validate(item)

    def progress_summary(self) -> list[schemas.TrackProgress]:
        """One row per active track (seeded order): item counts, done ratio and the minutes
        logged inside the current ISO week."""
        count_rows = self.session.execute(
            select(
                CurriculumItem.track_key,
                func.count(CurriculumItem.id),
                func.sum(case((CurriculumItem.status == ItemStatus.DONE, 1), else_=0)),
            ).group_by(CurriculumItem.track_key)
        ).all()
        counts: dict[str, tuple[int, int]] = {
            key: (int(total), int(done or 0)) for key, total, done in count_rows
        }

        week_start, week_end = week_bounds(week_key_for(today_key()))
        minute_rows = self.session.execute(
            select(CurriculumItem.track_key, func.sum(CurriculumProgressLog.minutes_added))
            .select_from(CurriculumProgressLog)
            .join(CurriculumItem, CurriculumItem.id == CurriculumProgressLog.item_id)
            .where(
                CurriculumProgressLog.day_key >= week_start,
                CurriculumProgressLog.day_key <= week_end,
            )
            .group_by(CurriculumItem.track_key)
        ).all()
        minutes: dict[str, int] = {key: int(total or 0) for key, total in minute_rows}

        out: list[schemas.TrackProgress] = []
        for track in self.list_tracks():
            total, done = counts.get(track.key, (0, 0))
            out.append(
                schemas.TrackProgress(
                    track_key=track.key,
                    items_total=total,
                    items_done=done,
                    pct=(done / total) if total else 0.0,
                    minutes_this_week=minutes.get(track.key, 0),
                    weekly_target_minutes=track.weekly_target_minutes,
                )
            )
        return out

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
