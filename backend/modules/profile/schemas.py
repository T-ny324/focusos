"""Public schemas for profile (analytics + self-model). M3, with `best_hours` default from M0.

Stats radar (2026-11): configurable attributes scored 0–100 from weighted sources, plus immutable
snapshots so each attribute's history is visible over time. Rules: README.md "Stats radar".
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from backend.core.clock import DayKey, WeekKey
from backend.core.types import SkipReason, TrackKey
from backend.modules.profile.enums import SnapshotTrigger, StatSourceKind
from backend.modules.tutor.schemas import TrackProgressOut, TrackStatus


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


# --- stats radar -------------------------------------------------------------------------

ATTRIBUTE_KEY_PATTERN = r"^[a-z0-9_]{1,40}$"
MIN_ACTIVE_ATTRIBUTES = 3
MAX_ACTIVE_ATTRIBUTES = 10
DEFAULT_PRACTICE_WINDOW_DAYS = 90
FULL_CONFIDENCE_ATTEMPTS = 40  # tutor_track / track_practice: n attempts for confidence 1.0
FULL_CONFIDENCE_ITEMS = 5  # track_progress: n curriculum items for confidence 1.0
SELF_RATING_CONFIDENCE = 0.3


class StatSourceIn(BaseModel):
    """One weighted input to an attribute. `ref` is a learning-track slug for `tutor_track`
    (see `GET /api/tutor/tracks`), a priority-track key for `track_practice` / `track_progress`,
    and unused for `self_rating`."""

    kind: StatSourceKind
    ref: str | None = Field(default=None, max_length=80)
    topic_prefix: str | None = Field(
        default=None,
        max_length=40,
        description="tutor_track: only topics whose name starts with this (rarely needed now)",
    )
    exclude_prefix: str | None = Field(
        default=None,
        max_length=40,
        description="tutor_track: skip topics whose name starts with this",
    )
    window_days: int | None = Field(
        default=None, ge=1, le=3650, description="track_practice: accuracy window; None = 90 days"
    )
    weight: float = Field(default=1.0, gt=0, le=10)
    fallback: bool = Field(
        default=False, description="counted only when no non-fallback source has data"
    )
    value: float | None = Field(
        default=None, ge=0, le=100, description="self_rating: the hand-set score (None = no data)"
    )


class StatSourceOut(StatSourceIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sort_order: int
    value_day: DayKey | None = Field(
        default=None, description="self_rating: the day `value` was last changed"
    )


class StatAttributeCreate(BaseModel):
    key: str = Field(pattern=ATTRIBUTE_KEY_PATTERN)
    name: str = Field(min_length=1, max_length=80)
    sort_order: int = 0
    active: bool = True
    sources: list[StatSourceIn] = Field(default_factory=list)


class StatAttributeUpdate(BaseModel):
    """PUT semantics: replaces name, sort_order, active and the whole source list.
    The key is fixed."""

    name: str = Field(min_length=1, max_length=80)
    sort_order: int = 0
    active: bool = True
    sources: list[StatSourceIn] = Field(default_factory=list)


class StatAttributeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    name: str
    sort_order: int
    active: bool
    sources: list[StatSourceOut]
    created_at: datetime
    updated_at: datetime


class SourceScore(BaseModel):
    """How one source contributed to an axis. `used` is False when it had no data, or when it is a
    fallback that was not needed."""

    kind: StatSourceKind
    ref: str | None
    weight: float
    fallback: bool
    used: bool
    score: float | None = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    n: int = Field(ge=0, description="evidence: attempts, curriculum items; 0 for self_rating")
    basis: str


class SkillRadarAxis(BaseModel):
    attribute_key: str
    name: str
    score: float | None = Field(ge=0, le=100, description="None = no data (never 0)")
    confidence: float = Field(ge=0, le=1)
    basis: str
    sources: list[SourceScore] = Field(default_factory=list)


class StatsRadar(BaseModel):
    computed_at: datetime
    day_key: DayKey
    axes: list[SkillRadarAxis] = Field(description="active attributes in sort order")
    strengths: list[str] = Field(description="attribute keys: top 2 by score among axes with data")
    weaknesses: list[str] = Field(
        description="attribute keys: bottom 2 among axes with data, never overlapping strengths"
    )


class SnapshotCreate(BaseModel):
    label: str | None = Field(default=None, max_length=80)
    note: str | None = Field(default=None, max_length=2000)


class SnapshotValueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    attribute_key: str
    attribute_name: str
    score: float | None
    confidence: float
    basis: str


class SnapshotTrackOut(BaseModel):
    """One learning track as it stood when the snapshot was taken (active tracks only)."""

    model_config = ConfigDict(from_attributes=True)

    track_id: int
    track_slug: str
    track_name: str
    status: TrackStatus
    weight: float
    target_level: int
    progress: float | None
    mean_level: float | None
    topics: int
    topics_seen: int
    attempts: int


class SnapshotOut(BaseModel):
    id: int
    taken_at: datetime
    day_key: DayKey
    label: str | None
    note: str | None
    trigger: SnapshotTrigger
    values: list[SnapshotValueOut] = Field(description="attributes' sort order at the time")
    overall_progress: float | None = Field(
        default=None, description="overall track progress then; None before tracks existed"
    )
    tracks: list[SnapshotTrackOut] = Field(default_factory=list)


class SnapshotSummary(BaseModel):
    id: int
    taken_at: datetime
    day_key: DayKey
    label: str | None
    note: str | None
    trigger: SnapshotTrigger
    attribute_count: int
    mean_score: float | None = Field(description="mean over values with data; None if none")
    overall_progress: float | None = None
    track_count: int = 0


class HistoryPoint(BaseModel):
    snapshot_id: int
    taken_at: datetime
    day_key: DayKey
    label: str | None
    trigger: SnapshotTrigger
    attribute_name: str = Field(description="the attribute's name when the snapshot was taken")
    score: float | None
    confidence: float


class StatHistory(BaseModel):
    attribute_key: str
    name: str = Field(description="current name, else the last name recorded in a snapshot")
    points: list[HistoryPoint] = Field(description="oldest first")
    current: SkillRadarAxis | None = Field(
        description="live value; None when the attribute is deleted or inactive"
    )


class TrackHistoryPoint(BaseModel):
    snapshot_id: int
    taken_at: datetime
    day_key: DayKey
    label: str | None
    trigger: SnapshotTrigger
    track_name: str = Field(description="the track's name when the snapshot was taken")
    progress: float | None
    mean_level: float | None
    topics: int
    topics_seen: int
    attempts: int


class TrackHistory(BaseModel):
    track_slug: str
    name: str = Field(description="current name, else the last name recorded in a snapshot")
    points: list[TrackHistoryPoint] = Field(description="oldest first")
    current: TrackProgressOut | None = Field(
        description="live progress (archived tracks included); None when the track is unknown"
    )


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
