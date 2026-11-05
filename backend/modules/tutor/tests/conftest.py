"""Tutor fixtures. Shared ones (`client`, `db`, clean bus) live in backend/conftest.py."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from backend.modules.tutor import service as tutor_service
from backend.modules.tutor.enums import TutorArea
from backend.modules.tutor.service import TutorService

NOW = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)
TODAY = "2026-11-05"
TOPICS = [
    (TutorArea.PROB, "Conditional probability"),
    (TutorArea.PROB, "Expectation"),
    (TutorArea.STATS, "Regression"),
    (TutorArea.FIN, "Options"),
    (TutorArea.CODE, "Dynamic programming"),
]

Freeze = Callable[[datetime], None]


@pytest.fixture
def freeze(monkeypatch: pytest.MonkeyPatch) -> Freeze:
    def _freeze(when: datetime) -> None:
        monkeypatch.setattr(tutor_service, "now_utc", lambda: when)

    _freeze(NOW)
    return _freeze


@pytest.fixture
def svc(db: Session, freeze: Freeze) -> TutorService:
    s = TutorService(db)
    for area, name in TOPICS:
        s.add_topic(area, name)
    return s
