"""Public schemas for the habits module (API contract)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from backend.core.clock import DayKey
from backend.core.types import HabitCadence

DAY_KEY_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


class HabitCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    cadence: HabitCadence = HabitCadence.DAILY
    target_per_week: int = Field(default=7, ge=1, le=7)
    sort_order: int = 0


class HabitUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    cadence: HabitCadence | None = None
    target_per_week: int | None = Field(default=None, ge=1, le=7)
    sort_order: int | None = None
    active: bool | None = None


class HabitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    cadence: HabitCadence
    target_per_week: int
    active: bool
    sort_order: int
    created_at: datetime


class StreakInfo(BaseModel):
    habit_id: int
    current_streak: int
    longest_streak: int
    last_checked_day: DayKey | None
    checks_this_week: int


class HabitTodayItem(BaseModel):
    habit: HabitOut
    checked: bool
    streak: int
    missed_yesterday: bool
    never_miss_twice_warning: bool = Field(
        description="Yesterday was missed and today is still unchecked (a second miss is pending)."
    )


class HabitsToday(BaseModel):
    day_key: DayKey
    items: list[HabitTodayItem]
    checked: int
    total: int


class CheckRequest(BaseModel):
    day_key: DayKey | None = Field(default=None, pattern=DAY_KEY_PATTERN)  # defaults to today


class HeatmapCell(BaseModel):
    day_key: DayKey
    checked: bool


class HabitHeatmap(BaseModel):
    habit_id: int
    weeks: int
    cells: list[HeatmapCell]
    completion_rate: float
