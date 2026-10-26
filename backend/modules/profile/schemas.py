"""Public schemas for profile (analytics + self-model). M3, with `best_hours` default from M0."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from backend.core.clock import DayKey, WeekKey
from backend.core.types import SkipReason, TrackKey


class DailyStat(BaseModel):
    day_key: DayKey
    focus_minutes: int
    sessions: int
    questions: int
    tier1_minutes: int
    tier2_minutes: int
    tier3_minutes: int
    habits_checked: int
    habits_total: int
    blocks_planned: int
    blocks_done: int
    blocks_skipped: int
    avg_focus_rating: float | None
    mvd_met: bool | None
    day_rating: int | None


class FocusHeatmapCell(BaseModel):
    dow: int = Field(ge=0, le=6)
    hour: int = Field(ge=0, le=23)
    minutes: int
    sessions: int
    avg_rating: float | None
    score: float | None = Field(description="rating-weighted focus quality 0–1, None if no data")


class BestHours(BaseModel):
    hours: list[int] = Field(description="Local hours ranked best-first for hard work")
    best_dows: list[int]
    confidence: float = Field(
        ge=0, le=1, description="0 = default from wake time, 1 = many sessions"
    )
    basis_sessions: int


class PlannedVsActual(BaseModel):
    track_key: TrackKey
    planned_minutes: int
    actual_minutes: int
    ratio: float | None


class EstimationAccuracy(BaseModel):
    median_ratio: float | None = Field(description="actual/planned; > 1 means I underestimate")
    over_rate: float | None = Field(description="share of blocks that ran over")
    by_track: list[PlannedVsActual]
    basis_blocks: int


class SkipTrigger(BaseModel):
    reason: SkipReason
    count: int
    share: float


class AvoidedTrack(BaseModel):
    track_key: TrackKey
    planned_blocks: int
    skipped_blocks: int
    skip_rate: float
    top_reason: SkipReason | None


class SkillRadarAxis(BaseModel):
    track_key: TrackKey
    score: float = Field(ge=0, le=100)
    basis: str


class AccuracyTrendPoint(BaseModel):
    week_key: WeekKey
    label: str
    accuracy: float
    attempts: int


class ManualSection(BaseModel):
    title: str
    text: str


class OperatingManual(BaseModel):
    generated_at: datetime
    version: int
    source: str = Field(description="rule | llm")
    sections: list[ManualSection]


class ProfileOverview(BaseModel):
    range_start: DayKey
    range_end: DayKey
    daily: list[DailyStat]
    heatmap: list[FocusHeatmapCell]
    best_hours: BestHours
    estimation: EstimationAccuracy
    skip_triggers: list[SkipTrigger]
    avoided: list[AvoidedTrack]
    radar: list[SkillRadarAxis]
    trends: list[AccuracyTrendPoint]
    manual: OperatingManual | None
