"""Sessions test helpers. The DB/client fixtures come from backend/conftest.py.

The clock fixture replaces `backend.modules.sessions.service.now_utc` and the router's
`today_key` (used for default query ranges) so tests control time regardless of the real date.
2026-10-26 is a Monday and BST ended on 2026-10-25, so London == UTC on the default day.
"""

from __future__ import annotations

import importlib
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from backend.core.clock import day_key_for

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
    # The package re-exports `router` (the APIRouter), which shadows the submodule as an
    # attribute, so the module object is taken from sys.modules for patching.
    router_module = importlib.import_module("backend.modules.sessions.router")
    monkeypatch.setattr(router_module, "today_key", lambda: day_key_for(fake()))
    return fake


def start_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"track_key": "probability", "intention": "Finish 10 problems"}
    payload.update(overrides)
    return payload


def finish_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"focus_rating": 4, "outcome": "done"}
    payload.update(overrides)
    return payload
