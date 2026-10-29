"""Public schemas for the applications pipeline (lightweight, not a CRM). M2."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.core.clock import DayKey
from backend.core.types import ApplicationStage, RoleType

DAY_KEY_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


class ApplicationCreate(BaseModel):
    company: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=160)
    role_type: RoleType = RoleType.OTHER
    stage: ApplicationStage = ApplicationStage.TO_APPLY
    next_action: str | None = Field(default=None, max_length=300)
    deadline: date | None = None
    url: str | None = None
    priority: int = Field(default=2, ge=1, le=3, description="1 = top target")
    notes: str | None = None
    # Backfill: day the application was sent, when created already in a sent stage (default today).
    applied_day: DayKey | None = None


class ApplicationUpdate(BaseModel):
    company: str | None = None
    role: str | None = None
    role_type: RoleType | None = None
    stage: ApplicationStage | None = None
    # None = unchanged; "" = clear (stored as NULL) for next_action, deadline, url and notes.
    next_action: str | None = None
    deadline: date | Literal[""] | None = None
    url: str | None = None
    priority: int | None = Field(default=None, ge=1, le=3)
    notes: str | None = None


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company: str
    role: str
    role_type: RoleType
    stage: ApplicationStage
    next_action: str | None
    deadline: date | None
    url: str | None
    priority: int
    notes: str | None
    applied_day: DayKey | None
    created_at: datetime
    updated_at: datetime


class PipelineSummary(BaseModel):
    by_stage: dict[ApplicationStage, int]
    applied_today: int
    applied_this_week: int
    due_soon: list[ApplicationOut]  # deadline within 7 days, not applied
    next_actions: list[ApplicationOut]
