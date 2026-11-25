"""Public schemas for the planner (time-blocked day plan). Manual M1; rule-based generator M2;
day plans for the Claude chat ("Today" view + plan tools) 2026-11.

Vocabulary (see README "Day plans"):
- a block's **title** is `action`; its detailed instructions are `notes`;
- **work kinds** (focus/study, review, habit, admin, project) need a `track_key` (derived from the
  learning track when omitted) and can start a focus session; break/meal/unavailable/stop have none;
- `learning_track` (a tutor track slug or name) and `mode` (tutor session modes) are the tutor's
  vocabulary; the learning track's `plan_track_key` picks the priority `track_key`;
- `topic_slugs` and `attempt_ids` link a block to tutor topics and due review items.
"""

from __future__ import annotations

from datetime import datetime, time
from typing import Literal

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
from backend.modules.tutor.schemas import Mode, TutorSessionMode

NOTES_MAX = 4000
SUMMARY_MAX = 300
MAX_PLAN_AGE_DAYS = 60
"""`PUT /day` refuses dates more than this many days in the past."""
LATE_GRACE_MINUTES = 15
"""The UI suggests dropping optional blocks once now > current block end + this. Suggestion only."""


class BlockIn(BaseModel):
    id: int | None = None  # existing block when editing
    start_time: time
    end_time: time
    track_key: TrackKey | None = Field(
        default=None,
        description="Required for work kinds unless derivable from the learning track (given, or "
        "the first topic's) through its plan_track_key; must be null/omitted "
        "for break, meal, unavailable and stop",
    )
    action: str = Field(min_length=1, max_length=300, description="The block's title / intention")
    place: str | None = Field(
        default=None, max_length=80, description="Where — for the implementation intention"
    )
    kind: BlockKind = BlockKind.FOCUS
    preset: PresetKind | None = None
    review_item_ids: list[int] = Field(default_factory=list)
    est_minutes: int | None = Field(default=None, ge=1)
    # --- day plans (2026-11) ---
    learning_track: str | None = Field(
        default=None,
        max_length=160,
        description="Tutor learning track (slug or name) the block works on; omitted, the first "
        "topic's track. Topics of a non-review block must belong to it",
    )
    mode: Mode | None = None
    notes: str | None = Field(default=None, max_length=NOTES_MAX)
    optional: bool = False
    priority: int = Field(default=2, ge=1, le=3, description="1 = must do, 3 = nice to have")
    topic_slugs: list[str] | None = Field(
        default=None,
        description="Tutor topic slugs ('hashing' or 'Code:hashing'); null keeps the existing "
        "links when editing, [] clears them",
    )
    attempt_ids: list[int] | None = Field(
        default=None,
        description="Tutor attempt ids (due review items) this block covers; null keeps, [] clears",
    )


class BlockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    order: int
    start_time: time
    end_time: time
    planned_minutes: int
    track_key: TrackKey | None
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
    # --- day plans (2026-11) ---
    learning_track: str | None = Field(
        default=None, description="Slug of the learning track the block works on"
    )
    mode: TutorSessionMode | None = None
    notes: str | None = None
    optional: bool = False
    priority: int = 2
    status_note: str | None = None
    moved_to_block_id: int | None = None
    actual_start: datetime | None = None
    actual_end: datetime | None = None
    external_id: str | None = None
    topic_slugs: list[str] = []
    attempt_ids: list[int] = []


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
    # --- day plans (2026-11) ---
    summary: str | None = None
    work_window_start: time | None = None
    hard_stop: time | None = None
    deferred_notes: str | None = None
    revision: int = 0


class PlanSave(BaseModel):
    day_key: DayKey | None = None
    blocks: list[BlockIn]
    available_minutes: int | None = None
    source: PlanSource = PlanSource.MANUAL
    expected_revision: int | None = Field(
        default=None, description="409 revision_mismatch when it is not the plan's revision"
    )
    # None keeps the stored value (the editor does not manage these).
    summary: str | None = Field(default=None, max_length=SUMMARY_MAX)
    work_window_start: time | None = None
    hard_stop: time | None = None
    deferred_notes: str | None = Field(default=None, max_length=NOTES_MAX)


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
    moved: int = Field(default=0, description="Carried over to another day (counted as not done)")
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


# --- day plans (2026-11): the chat's plan tools and the Today view --------------------------


class DayPlanSet(BaseModel):
    """`PUT /day`: idempotent replace of a day's *planned* blocks (see README "set_day")."""

    day_key: DayKey
    blocks: list[BlockIn]
    summary: str | None = Field(default=None, max_length=SUMMARY_MAX)
    work_window_start: time | None = None
    hard_stop: time | None = None
    deferred_notes: str | None = Field(default=None, max_length=NOTES_MAX)
    source: PlanSource = PlanSource.CHAT
    expected_revision: int | None = Field(
        default=None,
        description="Optimistic concurrency: 409 (with the current plan) when it is not the "
        "plan's current revision",
    )


UpdatableStatus = Literal["planned", "done", "partial", "skipped"]


class BlockUpdate(BaseModel):
    """`PATCH /blocks/{id}`: edit one block in place. Only the fields sent are changed."""

    status: UpdatableStatus | None = None
    status_note: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=NOTES_MAX)
    start_time: time | None = None
    end_time: time | None = None
    action: str | None = Field(default=None, min_length=1, max_length=300)
    optional: bool | None = None
    priority: int | None = Field(default=None, ge=1, le=3)
    learning_track: str | None = Field(
        default=None,
        max_length=160,
        description="Tutor learning track (slug or name) the block works on; omitted, the first "
        "topic's track. Topics of a non-review block must belong to it",
    )
    mode: Mode | None = None
    topic_slugs: list[str] | None = None
    attempt_ids: list[int] | None = None


class BlockMove(BaseModel):
    """`POST /blocks/{id}/move`: copy the block to another day, mark the original moved."""

    to_day_key: DayKey
    start_time: time | None = None
    end_time: time | None = None


class MoveResult(BaseModel):
    original: BlockOut = Field(description="The source block, now `moved` (or `partial` + link)")
    moved_to: BlockOut = Field(description="The new block on the target day")


class CarryOverRequest(BaseModel):
    from_day_key: DayKey
    to_day_key: DayKey


class UnmovedBlock(BaseModel):
    block: BlockOut
    reason: str


class CarryOverResult(BaseModel):
    from_day_key: DayKey
    to_day_key: DayKey
    moved: list[MoveResult]
    unmoved: list[UnmovedBlock]
    plan: PlanOut | None = Field(description="The target day's plan after the carry-over")


class BlockTopicOut(BaseModel):
    topic_id: int
    track: str = Field(description="learning track slug")
    slug: str
    name: str
    level: int
    label: str
    archived: bool = False


class BlockItemOut(BaseModel):
    attempt_id: int
    track: str = Field(description="learning track slug")
    topic: str
    item: str
    next_due: DayKey
    due: bool = Field(description="Due on the plan's day (next_due <= day_key, not superseded)")
    covered: bool = Field(
        description="Re-logged (same item or variant) in a tutor session linked to the block"
    )


class BlockTutorSessionOut(BaseModel):
    tutor_session_id: int
    mode: TutorSessionMode
    goal: str
    started_at: datetime
    ended_at: datetime | None
    attempts: int


class DayBlockOut(BlockOut):
    """A block as the Today view needs it: links resolved, window flags computed."""

    topics: list[BlockTopicOut] = []
    items: list[BlockItemOut] = []
    tutor_sessions: list[BlockTutorSessionOut] = []
    outside_window: bool = Field(default=False, description="Starts before work_window_start")
    after_hard_stop: bool = Field(default=False, description="Ends after hard_stop")


class DueItemSummary(BaseModel):
    attempt_id: int
    track: str = Field(description="learning track slug")
    topic: str
    item: str
    next_due: DayKey
    days_overdue: int


class Coverage(BaseModel):
    due_items_total: int
    scheduled: int = Field(description="Due items linked to a block of this plan")
    covered: int = Field(description="Linked items already re-logged in a linked session")
    unscheduled: list[DueItemSummary]


class Totals(BaseModel):
    planned_minutes: int = Field(description="Work-kind blocks that are not skipped/moved")
    done_minutes: int = Field(description="`actual_minutes` of done + partial blocks")
    by_track: dict[str, int] = Field(
        default_factory=dict, description="Planned minutes per learning track slug ('none')"
    )
    by_kind: dict[str, int] = Field(default_factory=dict, description="Planned minutes per kind")


class EffectiveWindow(BaseModel):
    start: time
    end: time
    from_plan: bool = Field(description="False when taken from prefs `plan_window`")


class DayPlanView(BaseModel):
    """`GET /day`: the plan (or `exists=false`), its blocks with links, coverage and totals."""

    day_key: DayKey
    exists: bool
    is_today: bool
    plan_id: int | None = None
    status: PlanStatus | None = None
    source: PlanSource | None = None
    revision: int | None = None
    summary: str | None = None
    work_window_start: time | None = None
    hard_stop: time | None = None
    deferred_notes: str | None = None
    available_minutes: int | None = None
    updated_at: datetime | None = None
    window: EffectiveWindow
    blocks: list[DayBlockOut] = []
    current_block_id: int | None = Field(
        default=None, description="Block covering now (local), only when is_today"
    )
    coverage: Coverage
    totals: Totals
    warnings: list[str] = Field(
        default_factory=list, description="Set by PUT /day: accepted-with-warnings"
    )


class CalendarEvent(BaseModel):
    """Future calendar-sync seam (`export_day`): one event per work-kind block."""

    uid: str
    block_id: int
    external_id: str | None
    start: datetime
    end: datetime
    title: str
    description: str | None
    kind: BlockKind
    status: BlockStatus
