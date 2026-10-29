"""Public schemas for the planner (time-blocked day plan). Manual M1; rule-based generator M2."""

from __future__ import annotations

from datetime import datetime, time

from pydantic import BaseModel, ConfigDict, Field

from backend.core.clock import DayKey
from backend.core.types import (
    BlockKind,
    BlockStatus,
    PlanSource,
    PlanStatus,
    PresetKind,
    SkipReason,
    TrackKey,
)


class BlockIn(BaseModel):
    id: int | None = None  # existing block when editing
    start_time: time
    end_time: time
    track_key: TrackKey
    action: str = Field(min_length=1, max_length=300, description="The specific thing I will do")
    place: str | None = Field(
        default=None, max_length=80, description="Where — for the implementation intention"
    )
    kind: BlockKind = BlockKind.FOCUS
    preset: PresetKind | None = None
    review_item_ids: list[int] = Field(default_factory=list)
    est_minutes: int | None = Field(default=None, ge=1)


class BlockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    order: int
    start_time: time
    end_time: time
    planned_minutes: int
    track_key: TrackKey
    action: str
    place: str | None
    kind: BlockKind
    preset: PresetKind | None
    status: BlockStatus
    skip_reason: SkipReason | None
    skip_note: str | None
    session_id: int | None
    actual_minutes: int | None
    review_item_ids: list[int] = []
    implementation_intention: str = Field(description='"At 09:00 I will <action> at <place>"')


class PlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    day_key: DayKey
    status: PlanStatus
    source: PlanSource
    available_minutes: int
    planned_minutes: int
    blocks: list[BlockOut]
    created_at: datetime
    updated_at: datetime


class PlanSave(BaseModel):
    day_key: DayKey | None = None
    blocks: list[BlockIn]
    available_minutes: int | None = None
    source: PlanSource = PlanSource.MANUAL


class NextBlock(BaseModel):
    block: BlockOut | None
    starts_in_minutes: int | None
    is_overdue: bool


class SkipRequest(BaseModel):
    reason: SkipReason
    note: str | None = Field(default=None, max_length=300)


class SmallestNextAction(BaseModel):
    """'What's the 2-minute version?' → a 5-minute block inserted before the stuck one."""

    text: str = Field(min_length=1, max_length=300)
    minutes: int = Field(default=5, ge=1, le=30)
    start_now: bool = True


class MvdRequirement(BaseModel):
    label: str
    target: float
    actual: float
    met: bool


class MvdStatus(BaseModel):
    day_key: DayKey
    requirements: list[MvdRequirement]
    met: bool


class CompletionStats(BaseModel):
    start: DayKey
    end: DayKey
    planned: int
    done: int
    partial: int
    skipped: int
    completion_rate: float
    planned_minutes: int
    actual_minutes: int
    top_skip_reasons: list[tuple[SkipReason, int]]


class PlanCopyRequest(BaseModel):
    """Copy a day's blocks (times, tracks, actions, places) into another day as new planned
    blocks."""

    from_day_key: DayKey
    to_day_key: DayKey
    replace: bool = Field(
        default=False, description="Drop the target day's untouched planned blocks first"
    )


class GenerateRequest(BaseModel):
    day_key: DayKey | None = None
    available_minutes: int | None = None
    window_start: time | None = None
    window_end: time | None = None
    top3: list[str] = Field(default_factory=list)
    replace: bool = False


class GenerateResult(BaseModel):
    plan: PlanOut
    # top3 entries that matched no track (or got no block), verbatim and in input order.
    unplaced_top3: list[str] = Field(default_factory=list)
    # Planned minutes of fixed blocks (review/MVD/applications/Tier 3) that did not fit the budget
    # or the planning window.
    dropped_minutes: int = 0
