"""Tutor schemas. Enum inputs are case-insensitive; invalid values list the valid ones (422)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from backend.core.clock import DayKey
from backend.modules.tutor.enums import (
    MASTERY_LABELS,
    MAX_HINT_RUNG,
    MAX_LEVEL,
    TutorArea,
    TutorErrorTag,
    TutorResult,
    TutorSessionMode,
)

__all__ = [
    "DAY_KEY_PATTERN",
    "MASTERY_LABELS",
    "TutorArea",
    "TutorErrorTag",
    "TutorResult",
    "TutorSessionMode",
]

DAY_KEY_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


def _coercer(enum_cls: type[StrEnum], label: str) -> Any:
    lookup = {m.value.lower(): m.value for m in enum_cls}
    valid = ", ".join(m.value for m in enum_cls)

    def coerce(value: Any) -> Any:
        if isinstance(value, StrEnum):
            return value.value
        if isinstance(value, str):
            hit = lookup.get(value.strip().lower())
            if hit is None:
                raise ValueError(f"invalid {label} {value!r}; valid values: {valid}")
            return hit
        raise ValueError(f"invalid {label} {value!r}; valid values: {valid}")

    return coerce


_tag_coerce = _coercer(TutorErrorTag, "error tag")


def _tags(value: Any) -> Any:
    if not isinstance(value, list | tuple):
        raise ValueError("error_tags must be a list")
    out: list[str] = []
    for raw in value:
        tag = _tag_coerce(raw)
        if tag not in out:
            out.append(tag)
    return out


Area = Annotated[TutorArea, BeforeValidator(_coercer(TutorArea, "area"))]
Result = Annotated[TutorResult, BeforeValidator(_coercer(TutorResult, "result"))]
Mode = Annotated[TutorSessionMode, BeforeValidator(_coercer(TutorSessionMode, "mode"))]
ErrorTags = Annotated[list[TutorErrorTag], BeforeValidator(_tags)]


class _In(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- topics ------------------------------------------------------------------------


class TopicCreate(_In):
    area: Area
    name: str = Field(min_length=1, max_length=80)


class TopicUpdate(_In):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    active: bool | None = None
    sort_order: int | None = None


class TopicOut(_Out):
    id: int
    area: TutorArea
    name: str
    slug: str
    sort_order: int
    active: bool
    created_at: datetime


# --- sessions ----------------------------------------------------------------------


class SessionStart(_In):
    mode: Mode
    goal: str = Field(min_length=1)
    plan_block_id: int | None = Field(
        default=None,
        description="planner block this session works on (the planner marks it active)",
    )


BlockStatusHint = Literal["done", "partial", "skipped"]


class SessionEnd(_In):
    gains: str | None = None
    habits_observed: str | None = None
    next_session_plan: list[str] = Field(
        default_factory=list,
        description="tutoring notes for the next session (not a day plan: use the planner)",
    )
    block_status: BlockStatusHint | None = Field(
        default=None,
        description="how to close the linked planner block; None = the planner's default (done)",
    )


class SessionTopicCount(BaseModel):
    area: TutorArea
    topic: str
    attempts: int


class SessionSummary(BaseModel):
    attempts: int
    by_result: dict[TutorResult, int]
    score: float | None
    avg_hint_rung: float | None
    pct_on_target: int | None
    error_tag_counts: dict[TutorErrorTag, int]
    topics: list[SessionTopicCount]
    duration_minutes: float


class SessionOut(BaseModel):
    id: int
    mode: TutorSessionMode
    goal: str
    started_at: datetime
    ended_at: datetime | None
    day_key: DayKey
    gains: str | None
    habits_observed: str | None
    next_session_plan: list[str]
    summary: SessionSummary | None
    imported: bool
    plan_block_id: int | None = None


# --- attempts ----------------------------------------------------------------------


class AttemptBase(_In):
    area: Area
    topic: str = Field(min_length=1, description="topic name or slug within the area")
    item: str = Field(min_length=1, max_length=300)
    is_variant_of: int | None = None
    result: Result
    hint_rung: int = Field(default=0, ge=0, le=MAX_HINT_RUNG)
    time_seconds: int | None = Field(default=None, ge=0)
    target_seconds: int = Field(ge=1)
    error_tags: ErrorTags = Field(default_factory=list)
    notes: str | None = None


class AttemptCreate(AttemptBase):
    session_id: int | None = Field(
        default=None, description="omit (or null) to log into the currently open session"
    )


class AttemptImport(AttemptBase):
    attempted_at: datetime | None = None


class AttemptOut(BaseModel):
    id: int
    session_id: int
    topic_id: int
    area: TutorArea
    topic: str
    item: str
    is_variant_of: int | None
    result: TutorResult
    hint_rung: int
    time_seconds: int | None
    target_seconds: int
    error_tags: list[TutorErrorTag]
    notes: str | None
    attempted_at: datetime
    day_key: DayKey
    interval_days: int
    next_due: DayKey
    superseded_by: int | None
    question_id: int | None


class DueItemOut(BaseModel):
    attempt_id: int
    session_id: int
    area: TutorArea
    topic: str
    item: str
    result: TutorResult
    hint_rung: int
    error_tags: list[TutorErrorTag]
    notes: str | None
    next_due: DayKey
    days_overdue: int
    is_variant_of: int | None
    interval_days: int


# --- mastery -----------------------------------------------------------------------


class MasteryOut(BaseModel):
    area: TutorArea
    topic: str
    slug: str
    level: int
    label: str
    last_seen: DayKey | None
    next_due: DayKey | None
    notes: str | None
    attempts: int = Field(default=0, description="attempts logged on this topic (all sessions)")


class MasteryUpdate(_In):
    area: Area
    topic: str = Field(min_length=1)
    level: int = Field(ge=0, le=MAX_LEVEL)
    notes: str | None = None


# --- error tags / habit notes / import ------------------------------------------------


class ErrorTagCounts(BaseModel):
    counts: dict[TutorErrorTag, int]
    attempts_considered: int
    sessions_considered: int


class HabitNoteCreate(_In):
    text: str = Field(min_length=1)


class HabitNoteOut(_Out):
    id: int
    text: str
    created_at: datetime


class SessionImport(_In):
    mode: Mode
    goal: str = Field(min_length=1)
    started_at: datetime | None = None
    ended_at: datetime | None = None
    gains: str | None = None
    habits_observed: str | None = None
    next_session_plan: list[str] = Field(default_factory=list)
    attempts: list[AttemptImport] = Field(default_factory=list)
