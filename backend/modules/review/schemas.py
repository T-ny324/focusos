"""Public schemas for review (morning plan, evening shutdown, weekly review)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from backend.core.clock import DayKey, WeekKey
from backend.core.types import SkipReason, TrackKey


class MorningPlanRequest(BaseModel):
    top3: list[str] = Field(max_length=3)
    energy: int | None = Field(default=None, ge=1, le=5)


class ShutdownRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    lesson: str = Field(min_length=1, max_length=500, description="One lesson from today")
    top3_tomorrow: list[str] = Field(max_length=3)
    notes: str | None = None


class DayReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    day_key: DayKey
    morning_done_at: datetime | None
    top3: list[str]
    energy: int | None
    shutdown_at: datetime | None
    rating: int | None
    lesson: str | None
    top3_tomorrow: list[str]
    notes: str | None


class TrackHours(BaseModel):
    track_key: TrackKey
    minutes: int
    target_minutes: int
    pct: float


class WeeklySummaryOut(BaseModel):
    week_key: WeekKey
    start: DayKey
    end: DayKey
    focus_minutes: int
    by_track: list[TrackHours]
    tier1_days: int = Field(description="Days with any Tier 1 work (0–7)")
    blocks_planned: int
    blocks_done: int
    completion_rate: float
    top_skip_reasons: list[tuple[SkipReason, int]]
    weakest_topics: list[str]
    questions_logged: int
    applications_sent: int
    habit_completion: float
    avg_day_rating: float | None
    lessons: list[str]
    narrative: str | None = None  # ReviewAgent (M4)


class WeeklyTargetsRequest(BaseModel):
    targets_minutes: dict[TrackKey, int] = Field(default_factory=dict)
    weights: dict[TrackKey, float] = Field(default_factory=dict)
    notes: str | None = None


class WeeklyReviewOut(BaseModel):
    week_key: WeekKey
    completed_at: datetime | None
    summary: WeeklySummaryOut
    notes: str | None
