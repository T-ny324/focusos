"""Public schemas for the sessions module (focus timer + distraction log)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from backend.core.clock import DayKey
from backend.core.types import PresetKind, SessionOutcome, SessionState, TrackKey


class TimerPreset(BaseModel):
    kind: PresetKind = PresetKind.DEEPWORK
    work_minutes: int | None = Field(default=None, ge=1, le=240)  # None for free-run
    break_minutes: int | None = Field(default=None, ge=0, le=60)


class SessionStart(BaseModel):
    track_key: TrackKey
    intention: str = Field(min_length=1, max_length=300, description="What exactly will I finish?")
    preset: TimerPreset = TimerPreset()
    plan_block_id: int | None = None
    planned_minutes: int | None = Field(default=None, ge=1)


class SessionUpdate(BaseModel):
    intention: str | None = Field(default=None, min_length=1, max_length=300)
    notes: str | None = None


class SessionFinish(BaseModel):
    focus_rating: int | None = Field(
        default=None, ge=1, le=5, description="Required unless outcome is abandoned"
    )
    outcome: SessionOutcome
    interruptions: int = Field(default=0, ge=0)
    notes: str | None = None
    ended_at: datetime | None = None  # defaults to now


class DistractionCreate(BaseModel):
    note: str = Field(default="", max_length=200, description="Empty = just 'distraction'")


class DistractionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    at: datetime
    note: str


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    track_key: TrackKey
    intention: str
    preset: TimerPreset
    plan_block_id: int | None
    day_key: DayKey
    state: SessionState
    started_at: datetime
    ended_at: datetime | None
    paused_at: datetime | None
    paused_seconds: int
    planned_minutes: int | None
    actual_minutes: int | None
    interruptions: int
    focus_rating: int | None
    outcome: SessionOutcome | None
    notes: str | None
    distractions: list[DistractionOut] = []


class TrackMinutes(BaseModel):
    track_key: TrackKey
    minutes: int
    sessions: int


class TodaySummary(BaseModel):
    day_key: DayKey
    focus_minutes: int
    sessions: int
    by_track: list[TrackMinutes]  # consumers map track_key -> tier via tracks.service
    distractions: int
    avg_focus_rating: float | None
    current_session_id: int | None
    target_minutes: int = 300  # prefs `daily_focus_target_minutes`


class HourDowCell(BaseModel):
    dow: int = Field(ge=0, le=6)
    hour: int = Field(ge=0, le=23)
    minutes: int
    sessions: int
    avg_rating: float | None


class SessionRange(BaseModel):
    start: DayKey
    end: DayKey
