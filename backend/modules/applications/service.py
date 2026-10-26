"""Applications service — public interface. M2."""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.core.clock import DayKey
from backend.core.types import ApplicationStage
from backend.modules.applications import schemas


class ApplicationsService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_applications(
        self, *, stage: ApplicationStage | None = None, active_only: bool = True
    ) -> list[schemas.ApplicationOut]:
        raise NotImplementedError("applications.list: M2")

    def create(self, data: schemas.ApplicationCreate) -> schemas.ApplicationOut:
        raise NotImplementedError("applications.create: M2")

    def update(
        self, application_id: int, data: schemas.ApplicationUpdate
    ) -> schemas.ApplicationOut:
        """Moving to `applied` stamps applied_day. Publishes ApplicationUpdated."""
        raise NotImplementedError("applications.update: M2")

    def delete(self, application_id: int) -> None:
        raise NotImplementedError("applications.delete: M2")

    def summary(self, day_key: DayKey | None = None) -> schemas.PipelineSummary:
        raise NotImplementedError("applications.summary: M2")

    def sent_count(self, day_key: DayKey) -> int:
        """Used by planner (daily 'send 2 applications' item) and review."""
        raise NotImplementedError("applications.sent_count: M2")

    def deadlines(self, days: int = 7) -> list[schemas.ApplicationOut]:
        raise NotImplementedError("applications.deadlines: M2")
