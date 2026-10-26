"""Planner test helpers. The DB/client fixtures come from backend/conftest.py.

`clock` freezes time for the planner (`now_utc`, `now_local`, `today_key` in service.py and the
router's `today_key`) and for sessions (`now_utc`), so day keys, "starts in" maths and session
minutes are deterministic. 2026-10-26 is a Monday; BST ended on 2026-10-25, so London == UTC.

`seeded` creates the rows the planner reads from other modules through their own services
(tracks, habits, prefs) without importing the registry.
"""

from __future__ import annotations

import importlib
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy.orm import Session

from backend.core.clock import day_key_for, tz
from backend.core.prefs import PrefsService
from backend.core.types import PresetKind
from backend.modules.habits.schemas import HabitCreate
from backend.modules.habits.service import HabitsService
from backend.modules.planner import schemas
from backend.modules.planner.service import PlannerService
from backend.modules.tracks.schemas import TrackCreate
from backend.modules.tracks.service import TracksService

MONDAY_10 = datetime(2026, 10, 26, 10, 0, tzinfo=UTC)
DAY = "2026-10-26"
MVD_PREF_VALUE: dict[str, Any] = {
    "questions": {"probability": 3, "leetcode": 1},
    "habits_all": True,
    "focus_minutes": 0,
}
BUDGETS = {"mon": 480, "tue": 480, "wed": 480, "thu": 480, "fri": 480, "sat": 240, "sun": 240}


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
    monkeypatch.setattr("backend.modules.planner.service.now_utc", fake)
    monkeypatch.setattr(
        "backend.modules.planner.service.now_local", lambda: fake.now.astimezone(tz())
    )
    monkeypatch.setattr("backend.modules.planner.service.today_key", lambda: day_key_for(fake.now))
    # The package re-exports `router` (the APIRouter), which shadows the submodule as an
    # attribute, so the module object is taken from sys.modules for patching.
    router_module = importlib.import_module("backend.modules.planner.router")
    monkeypatch.setattr(router_module, "today_key", lambda: day_key_for(fake.now))
    monkeypatch.setattr("backend.modules.sessions.service.now_utc", fake)
    return fake


@pytest.fixture
def seeded(db: Session) -> Session:
    tracks = TracksService(db)
    tracks.create_track(
        TrackCreate(
            key="probability", name="Probability", tier=1, default_preset=PresetKind.POMODORO
        )
    )
    tracks.create_track(
        TrackCreate(key="leetcode", name="LeetCode", tier=1, default_preset=PresetKind.POMODORO)
    )
    tracks.create_track(
        TrackCreate(key="fpga", name="FPGA", tier=2, default_preset=PresetKind.DEEPWORK)
    )
    habits = HabitsService(db)
    habits.create(HabitCreate(name="Up by 08:00"))
    habits.create(HabitCreate(name="Exercise", target_per_week=5))
    PrefsService(db).seed({"budget_minutes": BUDGETS, "minimum_viable_day": MVD_PREF_VALUE})
    return db


@pytest.fixture
def svc(seeded: Session, clock: FakeClock) -> PlannerService:
    return PlannerService(seeded)


def block(start: str, end: str, track: str = "probability", **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "start_time": start,
        "end_time": end,
        "track_key": track,
        "action": f"work on {track} from {start}",
    }
    payload.update(overrides)
    return payload


def save(svc: PlannerService, *blocks: dict[str, Any], **overrides: Any) -> schemas.PlanOut:
    payload: dict[str, Any] = {"blocks": list(blocks)}
    payload.update(overrides)
    return svc.save_plan(schemas.PlanSave.model_validate(payload))
