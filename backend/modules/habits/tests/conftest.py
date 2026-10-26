"""Habits test helpers. Shared fixtures (`client`, `db`, clean bus) live in backend/conftest.py."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import pytest

from backend.modules.habits import service as habits_service

Freeze = Callable[[str], None]


@pytest.fixture
def freeze(monkeypatch: pytest.MonkeyPatch) -> Freeze:
    """Pin the service clock to noon UTC on `day_key`. With Europe/London and the 04:00
    rollover, noon UTC always falls on that same logical day."""

    def _freeze(day_key: str) -> None:
        y, m, d = (int(part) for part in day_key.split("-"))
        monkeypatch.setattr(habits_service, "now_utc", lambda: datetime(y, m, d, 12, tzinfo=UTC))
        monkeypatch.setattr(habits_service, "today_key", lambda: day_key)

    return _freeze
