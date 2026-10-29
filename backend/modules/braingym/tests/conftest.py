"""Braingym fixtures. `client`, `db`, the in-memory DB and clean bus come from backend/conftest.py.
List `client` before `db`/`svc` in a test signature (the app lifespan re-creates the engine)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from backend.core.events import DomainEvent, bus
from backend.modules.braingym import service as braingym_service
from backend.modules.braingym.service import BraingymService

NOW = datetime(2026, 10, 26, 12, 0, tzinfo=UTC)
"""Monday 26 Oct 2026, 12:00 UTC -> logical day 2026-10-26."""
DAY = "2026-10-26"

SetNow = Callable[[datetime], None]


@pytest.fixture
def set_now(monkeypatch: pytest.MonkeyPatch) -> SetNow:
    def _set(moment: datetime) -> None:
        key = moment.astimezone(UTC).date().isoformat()
        monkeypatch.setattr(braingym_service, "now_utc", lambda: moment)
        monkeypatch.setattr(braingym_service, "today_key", lambda: key)

    return _set


@pytest.fixture
def frozen_now(set_now: SetNow) -> datetime:
    set_now(NOW)
    return NOW


@pytest.fixture
def advance(monkeypatch: pytest.MonkeyPatch) -> Callable[[], None]:
    """Make the clock tick one second per call so solves order deterministically."""
    state = {"t": NOW}

    def _now() -> datetime:
        state["t"] = state["t"] + timedelta(seconds=1)
        return state["t"]

    monkeypatch.setattr(braingym_service, "now_utc", _now)
    monkeypatch.setattr(braingym_service, "today_key", lambda: DAY)
    return lambda: None


@pytest.fixture
def svc(db: Session) -> BraingymService:
    return BraingymService(db)


@pytest.fixture
def events() -> list[DomainEvent]:
    seen: list[DomainEvent] = []
    from backend.core.domain_events import ChessEntryLogged, CubeSolveLogged

    bus.subscribe(CubeSolveLogged, seen.append)
    bus.subscribe(ChessEntryLogged, seen.append)
    return seen
