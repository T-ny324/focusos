"""Tutor schemas. Enum inputs are case-insensitive; invalid values list the valid ones (422).

Learning tracks (2026-11-25): topics belong to exactly one track; `track` in inputs is a track
slug or name, `topic` a topic name or slug, optionally written as `track:topic` / `track/topic`.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from backend.core.clock import DayKey
from backend.modules.tutor.enums import (
    DEFAULT_TARGET_LEVEL,
    DEFAULT_TRACK_WEIGHT,
    MASTERY_LABELS,
    MAX_HINT_RUNG,
    MAX_LEVEL,
    TrackStatus,
    TutorErrorTag,
    TutorResult,
    TutorSessionMode,
)

__all__ = [
    "DAY_KEY_PATTERN",
    "MASTERY_LABELS",
    "TrackStatus",
    "TutorErrorTag",
    "TutorResult",
    "TutorSessionMode",
]

DAY_KEY_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
TRACK_REF_MAX = 160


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


Result = Annotated[TutorResult, BeforeValidator(_coercer(TutorResult, "result"))]
Mode = Annotated[TutorSessionMode, BeforeValidator(_coercer(TutorSessionMode, "mode"))]
ErrorTags = Annotated[list[TutorErrorTag], BeforeValidator(_tags)]
TrackRef = Annotated[str, Field(min_length=1, max_length=TRACK_REF_MAX)]
"""A track by slug (`ml-frameworks-pytorch`) or name (case-insensitive)."""


class _In(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- tracks ------------------------------------------------------------------------


class TrackCreate(_In):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=1000)
    colour: str | None = Field(default=None, max_length=16, description="e.g. #2dd4bf")
    icon: str | None = Field(default=None, max_length=40)
    weight: float = Field(
        default=DEFAULT_TRACK_WEIGHT, gt=0, le=10, description="share in the overall progress"
    )
    target_level: int = Field(
        default=DEFAULT_TARGET_LEVEL,
        ge=1,
        le=MAX_LEVEL,
        description="the mastery level that counts as 100 % for a topic",
    )
    plan_track_key: str | None = Field(
        default=None,
        max_length=64,
        description="priority track (tracks.key) that day plans and the practice mirror file "
        "this track's work under; null = plans need an explicit track_key",
    )
    sort_order: int | None = None


class TrackUpdate(_In):
    """Only the fields sent are changed (`plan_track_key: null` clears it). The slug is fixed."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=1000)
    colour: str | None = Field(default=None, max_length=16)
    icon: str | None = Field(default=None, max_length=40)
    weight: float | None = Field(default=None, gt=0, le=10)
    target_level: int | None = Field(default=None, ge=1, le=MAX_LEVEL)
    plan_track_key: str | None = Field(default=None, max_length=64)
    sort_order: int | None = None


class TrackOut(BaseModel):
    id: int
    name: str
    slug: str
    description: str | None
    colour: str | None
    icon: str | None
    status: TrackStatus
    weight: float
    target_level: int
    sort_order: int
    plan_track_key: str | None
    created_at: datetime
    archived_at: datetime | None
    topics_active: int = Field(description="active topics (an archived track keeps counting them)")
    topics_archived: int


# --- topics ------------------------------------------------------------------------


class TopicCreate(_In):
    track: TrackRef
    name: str = Field(min_length=1, max_length=80)


class TopicUpdate(_In):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    active: bool | None = None
    sort_order: int | None = None


class TopicMove(_In):
    track: TrackRef


class TopicOut(BaseModel):
    id: int
    track_id: int
    track: str = Field(description="the track's slug")
    name: str
    slug: str
    sort_order: int
    active: bool
    archived_at: datetime | None
    archived: bool = Field(description="the topic or its track is archived")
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
    track: str | None = Field(default=None, description="track slug (summaries since 2026-11-25)")
    area: str | None = Field(default=None, description="legacy area in older summaries")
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
    topic: str = Field(
        min_length=1,
        description="topic name or slug; `track:topic` when the same slug exists in two tracks",
    )
    track: TrackRef | None = Field(
        default=None, description="the topic's track (slug or name); optional disambiguation"
    )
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
    track: str = Field(description="track slug")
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
    track: str = Field(description="track slug")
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
    topic_id: int
    track: str = Field(description="track slug")
    topic: str
    slug: str
    level: int
    label: str
    last_seen: DayKey | None
    next_due: DayKey | None
    notes: str | None
    attempts: int = Field(default=0, description="attempts logged on this topic (all sessions)")
    archived: bool = Field(default=False, description="the topic or its track is archived")


class MasteryUpdate(_In):
    topic: str = Field(min_length=1)
    track: TrackRef | None = None
    level: int = Field(ge=0, le=MAX_LEVEL)
    notes: str | None = None


# --- progress ----------------------------------------------------------------------


class TopicLevelOut(BaseModel):
    topic_id: int
    name: str
    slug: str
    level: int
    label: str
    attempts: int
    active: bool


class TrackProgressOut(BaseModel):
    id: int
    slug: str
    name: str
    status: TrackStatus
    colour: str | None
    weight: float
    target_level: int
    sort_order: int
    progress: float | None = Field(
        description="0–100: mean over active topics of min(1, level/target); None without topics"
    )
    mean_level: float | None
    topics: int = Field(description="active topics counted")
    topics_seen: int = Field(description="active topics with level > 0 or a last_seen day")
    attempts: int
    topic_levels: list[TopicLevelOut] = Field(description="active topics, then archived ones")


class ProgressOut(BaseModel):
    computed_at: datetime
    day_key: DayKey
    overall: float | None = Field(
        description="weight-weighted mean of the ACTIVE tracks with progress; None if none"
    )
    tracks: list[TrackProgressOut] = Field(description="active tracks first (sort order)")
    include_archived: bool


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
