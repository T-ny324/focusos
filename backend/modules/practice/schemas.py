"""Public schemas for the practice module (question log + spaced repetition)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from backend.core.clock import DayKey, WeekKey
from backend.core.types import QuestionKind, QuestionOutcome, ReviewResult


class QuestionCreate(BaseModel):
    """Create body, also the PUT body (full replacement). Whitespace is stripped so `source`
    "LeetCode " and "LeetCode" are the same source in quick-defaults."""

    model_config = ConfigDict(str_strip_whitespace=True)

    kind: QuestionKind
    source: str = Field(
        min_length=1, max_length=120, description="e.g. TradingInterview, Green book, LeetCode"
    )
    title: str | None = Field(default=None, max_length=200, description="Problem name/number")
    topics: list[str] = Field(
        default_factory=list, description="e.g. conditional-prob, dp, two-pointers"
    )
    difficulty: int = Field(default=3, ge=1, le=5)
    outcome: QuestionOutcome
    time_minutes: float | None = Field(default=None, ge=0)
    language: str | None = Field(default=None, max_length=20, description="C++ / Python (LeetCode)")
    insight: str | None = Field(
        default=None, max_length=2000, description="Key insight / what I missed"
    )
    url: str | None = None
    logged_at: datetime | None = None  # defaults to now
    auto_enqueue: bool = Field(
        default=True,
        exclude=True,
        description="False skips the automatic review item for failed/hint outcomes (used by "
        "callers that run their own spaced repetition, e.g. the tutor module)",
    )


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: QuestionKind
    source: str
    title: str | None
    topics: list[str]
    difficulty: int
    outcome: QuestionOutcome
    time_minutes: float | None
    language: str | None
    insight: str | None
    url: str | None
    logged_at: datetime
    day_key: DayKey
    review_item_id: int | None = None


class QuickDefaults(BaseModel):
    """What the quick-log form pre-fills so logging takes < 20 s."""

    kind: QuestionKind
    source: str | None
    language: str | None
    recent_sources: list[str]
    recent_topics: list[str]


class TodayPractice(BaseModel):
    day_key: DayKey
    total: int
    by_kind: dict[QuestionKind, int]
    solved: int
    failed_or_hint: int
    due_reviews: int


class TopicStat(BaseModel):
    topic: str
    kind: QuestionKind
    attempts: int
    solved: int
    accuracy: float
    avg_minutes: float | None
    last_attempt_day: DayKey | None


class AccuracyTrendPoint(BaseModel):
    week_key: WeekKey
    kind: QuestionKind
    attempts: int
    accuracy: float
    avg_minutes: float | None


# --- spaced repetition (M2) ------------------------------------------------------


class ReviewItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question: QuestionOut
    ease: float
    interval_days: int
    due_day: DayKey
    reps: int
    lapses: int
    last_result: ReviewResult | None
    last_reviewed_day: DayKey | None


class ReviewRequest(BaseModel):
    result: ReviewResult
    time_minutes: float | None = None
    note: str | None = None


class ReviewQueueSummary(BaseModel):
    due_today: int
    due_tomorrow: int
    total_items: int
    reviewed_today: int
