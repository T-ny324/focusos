"""Practice-module fixtures. `client`, `db`, the in-memory DB and the clean event bus come from
backend/conftest.py automatically. List `client` before `db`/`svc`/`log` in a test signature:
the app lifespan re-creates the engine, and a session opened earlier would point at the old one."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy.orm import Session

from backend.core.types import QuestionKind, QuestionOutcome
from backend.modules.practice import schemas
from backend.modules.practice.service import PracticeService

NOW = datetime(2026, 10, 26, 12, 0, tzinfo=UTC)
"""Monday 26 Oct 2026, 12:00 UTC (GMT; clocks went back on the 25th) -> day 2026-10-26, 2026-W44."""

LogFn = Callable[..., schemas.QuestionOut]


def at(day: str, hour: int = 12) -> datetime:
    """A UTC instant that falls inside the logical day `day` (noon is safe in GMT and BST)."""
    return datetime.fromisoformat(day).replace(hour=hour, tzinfo=UTC)


@pytest.fixture
def frozen_now(monkeypatch: pytest.MonkeyPatch) -> datetime:
    monkeypatch.setattr("backend.modules.practice.service.now_utc", lambda: NOW)
    return NOW


@pytest.fixture
def svc(db: Session) -> PracticeService:
    return PracticeService(db)


@pytest.fixture
def log(svc: PracticeService) -> LogFn:
    """log(**overrides) -> QuestionOut, with a solved probability question as the baseline."""

    def _log(**overrides: Any) -> schemas.QuestionOut:
        payload: dict[str, Any] = {
            "kind": QuestionKind.PROBABILITY,
            "source": "Green book",
            "outcome": QuestionOutcome.SOLVED,
        }
        payload.update(overrides)
        return svc.log_question(schemas.QuestionCreate(**payload))

    return _log
