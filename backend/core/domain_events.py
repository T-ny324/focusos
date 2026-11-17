"""All domain events. This file is a contract: modules publish these and consumers subscribe.

Add fields freely (additive), never rename or remove without updating every consumer.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from backend.core.clock import DayKey, WeekKey
from backend.core.events import DomainEvent
from backend.core.types import (
    AgentName,
    ProposalKind,
    QuestionKind,
    QuestionOutcome,
    ReviewResult,
    SessionOutcome,
    SkipReason,
    TrackKey,
)

# --- habits -------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class HabitChecked(DomainEvent):
    habit_id: int
    day_key: DayKey


@dataclass(frozen=True, kw_only=True)
class HabitUnchecked(DomainEvent):
    habit_id: int
    day_key: DayKey


# --- sessions -----------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class SessionStarted(DomainEvent):
    session_id: int
    track_key: TrackKey
    day_key: DayKey
    plan_block_id: int | None
    planned_minutes: int | None


@dataclass(frozen=True, kw_only=True)
class SessionCompleted(DomainEvent):
    session_id: int
    track_key: TrackKey
    day_key: DayKey
    plan_block_id: int | None
    planned_minutes: int | None
    actual_minutes: int
    focus_rating: int | None
    outcome: SessionOutcome
    interruptions: int
    distractions: int


@dataclass(frozen=True, kw_only=True)
class DistractionLogged(DomainEvent):
    session_id: int
    track_key: TrackKey
    note: str


# --- practice -----------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class QuestionLogged(DomainEvent):
    question_id: int
    kind: QuestionKind
    topics: tuple[str, ...]
    difficulty: int
    outcome: QuestionOutcome
    time_minutes: float | None
    day_key: DayKey


@dataclass(frozen=True, kw_only=True)
class ReviewItemReviewed(DomainEvent):
    review_item_id: int
    question_id: int
    result: ReviewResult
    next_due_day: DayKey
    day_key: DayKey


# --- tracks / projects ---------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class CurriculumItemUpdated(DomainEvent):
    item_id: int
    track_key: TrackKey
    progress_pct: int
    minutes_added: int
    completed: bool
    day_key: DayKey


@dataclass(frozen=True, kw_only=True)
class ProjectLogged(DomainEvent):
    project_id: int
    track_key: TrackKey
    minutes: int
    day_key: DayKey


# --- braingym -----------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class CubeSolveLogged(DomainEvent):
    solve_id: int
    time_ms: int
    day_key: DayKey


@dataclass(frozen=True, kw_only=True)
class ChessEntryLogged(DomainEvent):
    entry_id: int
    kind: str
    minutes: int
    day_key: DayKey


# --- applications -------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class ApplicationUpdated(DomainEvent):
    application_id: int
    stage: str
    newly_applied: bool
    day_key: DayKey


# --- planner ------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class PlanCreated(DomainEvent):
    plan_id: int
    day_key: DayKey
    source: str
    blocks: int
    planned_minutes: int


@dataclass(frozen=True, kw_only=True)
class BlockStarted(DomainEvent):
    block_id: int
    plan_id: int
    track_key: TrackKey
    session_id: int
    day_key: DayKey


@dataclass(frozen=True, kw_only=True)
class BlockCompleted(DomainEvent):
    block_id: int
    plan_id: int
    track_key: TrackKey | None  # None for trackless kinds (break, meal, unavailable, stop)
    planned_minutes: int
    actual_minutes: int
    partial: bool
    day_key: DayKey


@dataclass(frozen=True, kw_only=True)
class BlockSkipped(DomainEvent):
    block_id: int
    plan_id: int
    track_key: TrackKey | None  # None for trackless kinds (break, meal, unavailable, stop)
    reason: SkipReason
    note: str | None
    planned_minutes: int
    day_key: DayKey


# --- review -------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class MorningPlanDone(DomainEvent):
    day_key: DayKey
    top3: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class DayShutdown(DomainEvent):
    day_key: DayKey
    rating: int
    lesson: str
    top3_tomorrow: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class WeeklyReviewCompleted(DomainEvent):
    week_key: WeekKey


# --- tutor --------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class TutorSessionStarted(DomainEvent):
    """A Claude-tutor session opened. `plan_block_id` is the planner block it was started for
    (opaque int; the planner marks that block active)."""

    session_id: int
    day_key: DayKey
    plan_block_id: int | None


@dataclass(frozen=True, kw_only=True)
class TutorSessionEnded(DomainEvent):
    """A Claude-tutor session was closed (not published for historical imports). `plan_block_id`
    and `block_status` ("done" | "partial" | "skipped", None = the planner's default) tell the
    planner how to close the linked block; `ended_at` is the session's end (UTC)."""

    session_id: int
    day_key: DayKey
    attempts: int
    plan_block_id: int | None = None
    block_status: str | None = None
    ended_at: datetime | None = None


# --- agents -------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class ProposalDecided(DomainEvent):
    proposal_id: int
    agent: AgentName
    kind: ProposalKind
    accepted: bool


ALL_EVENTS: tuple[type[DomainEvent], ...] = (
    HabitChecked,
    HabitUnchecked,
    SessionStarted,
    SessionCompleted,
    DistractionLogged,
    QuestionLogged,
    ReviewItemReviewed,
    CurriculumItemUpdated,
    ProjectLogged,
    CubeSolveLogged,
    ChessEntryLogged,
    ApplicationUpdated,
    PlanCreated,
    BlockStarted,
    BlockCompleted,
    BlockSkipped,
    MorningPlanDone,
    DayShutdown,
    WeeklyReviewCompleted,
    TutorSessionStarted,
    TutorSessionEnded,
    ProposalDecided,
)
