"""Public schemas for the tracks module (API contract)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from backend.core.clock import DayKey
from backend.core.types import CurriculumItemKind, ItemStatus, PresetKind, ProjectStatus, TrackKey


class TrackCreate(BaseModel):
    key: TrackKey = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=1, max_length=120)
    tier: int = Field(default=2, ge=1, le=3)
    weight: float = Field(default=0.5, ge=0, le=1)
    weekly_target_minutes: int = Field(default=0, ge=0)
    color: str | None = None
    url: str | None = None
    default_preset: PresetKind = PresetKind.DEEPWORK
    description: str | None = None
    sort_order: int = 0


class TrackUpdate(BaseModel):
    name: str | None = None
    tier: int | None = Field(default=None, ge=1, le=3)
    weight: float | None = Field(default=None, ge=0, le=1)
    weekly_target_minutes: int | None = Field(default=None, ge=0)
    color: str | None = None
    url: str | None = None
    default_preset: PresetKind | None = None
    description: str | None = None
    active: bool | None = None
    sort_order: int | None = None


class TrackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: TrackKey
    name: str
    tier: int
    weight: float
    weekly_target_minutes: int
    color: str | None
    url: str | None
    default_preset: PresetKind
    description: str | None
    active: bool
    sort_order: int


# --- curriculum (M1: TradingInterview modules; M2: all tracks) ---------------------


class CurriculumItemCreate(BaseModel):
    track_key: TrackKey
    title: str = Field(min_length=1, max_length=200)
    kind: CurriculumItemKind = CurriculumItemKind.MILESTONE
    order: int = 0
    est_minutes: int | None = Field(default=None, ge=0)
    url: str | None = None
    notes: str | None = None


class CurriculumItemUpdate(BaseModel):
    title: str | None = None
    kind: CurriculumItemKind | None = None
    order: int | None = None
    est_minutes: int | None = None
    url: str | None = None
    notes: str | None = None
    status: ItemStatus | None = None


class CurriculumProgress(BaseModel):
    """Manual progress (e.g. a TradingInterview module): sets %, adds minutes, appends notes."""

    progress_pct: int = Field(ge=0, le=100)
    minutes_added: int = Field(default=0, ge=0)
    notes: str | None = None


class CurriculumItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    track_key: TrackKey
    title: str
    kind: CurriculumItemKind
    order: int
    est_minutes: int | None
    url: str | None
    notes: str | None
    status: ItemStatus
    progress_pct: int
    time_spent_minutes: int
    completed_at: datetime | None
    updated_at: datetime


# --- projects (M2) --------------------------------------------------------------


class ProjectCreate(BaseModel):
    track_key: TrackKey
    name: str = Field(min_length=1, max_length=120)
    goal: str
    next_action: str | None = None
    blockers: str | None = None
    status: ProjectStatus = ProjectStatus.ACTIVE


class ProjectUpdate(BaseModel):
    name: str | None = None
    goal: str | None = None
    next_action: str | None = None
    blockers: str | None = None
    status: ProjectStatus | None = None


class ProjectLogCreate(BaseModel):
    text: str = Field(min_length=1)
    minutes: int = Field(default=0, ge=0, le=1440)


class ProjectLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    text: str
    minutes: int
    day_key: DayKey
    created_at: datetime


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    track_key: TrackKey
    name: str
    goal: str
    next_action: str | None
    blockers: str | None
    status: ProjectStatus
    created_at: datetime
    updated_at: datetime
    total_minutes: int = 0
    last_entry_at: datetime | None = None


class TrackProgress(BaseModel):
    track_key: TrackKey
    items_total: int
    items_done: int
    pct: float
    minutes_this_week: int
    weekly_target_minutes: int
