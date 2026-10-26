"""Sessions test helpers. The DB/client fixtures come from backend/conftest.py.

The clock fixture replaces `backend.modules.sessions.service.now_utc` so tests control time.
2026-10-26 is a Monday and BST ended on 2026-10-25, so London == UTC on the default day.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

MONDAY_10 = datetime(2026, 10, 26, 10, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def set(self, at: datetime) -> datetime:
        self.now = at
        return self.now

    def advance(self, **delta: float) -> datetime:
        self.now += timedelta(**delta)
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    fake = FakeClock(MONDAY_10)
    monkeypatch.setattr("backend.modules.sessions.service.now_utc", fake)
    return fake


def start_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"track_key": "probability", "intention": "Finish 10 problems"}
    payload.update(overrides)
    return payload


def finish_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"focus_rating": 4, "outcome": "done"}
    payload.update(overrides)
    return payload
