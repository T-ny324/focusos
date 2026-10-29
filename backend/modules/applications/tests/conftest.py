"""Applications test helpers. Shared fixtures (`client`, `db`, clean bus): backend/conftest.py.
List `client` before `db`/`svc` in a test signature (the app lifespan re-creates the engine)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from backend.core.domain_events import ApplicationUpdated
from backend.core.events import bus
from backend.modules.applications import service as applications_service
from backend.modules.applications.service import ApplicationsService

Freeze = Callable[[str], None]
TODAY = "2026-10-28"  # Wednesday, ISO week 2026-W44 (Mon 26 Oct - Sun 1 Nov)


@pytest.fixture
def freeze(monkeypatch: pytest.MonkeyPatch) -> Freeze:
    def _freeze(day_key: str) -> None:
        y, m, d = (int(part) for part in day_key.split("-"))
        monkeypatch.setattr(
            applications_service, "now_utc", lambda: datetime(y, m, d, 12, tzinfo=UTC)
        )
        monkeypatch.setattr(applications_service, "today_key", lambda: day_key)

    return _freeze


@pytest.fixture(autouse=True)
def today(freeze: Freeze) -> str:
    freeze(TODAY)
    return TODAY


@pytest.fixture
def svc(db: Session) -> ApplicationsService:
    return ApplicationsService(db)


@pytest.fixture
def events() -> list[ApplicationUpdated]:
    got: list[ApplicationUpdated] = []
    bus.subscribe(ApplicationUpdated, got.append)
    return got
