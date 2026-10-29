from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.clock import now_utc
from backend.core.db import Base, UTCDateTime, str_enum
from backend.core.types import QuestionKind, QuestionOutcome, ReviewResult


class Question(Base):
    """One attempted question (probability / brainteaser / LeetCode). BRIEF §2 Tier 1 fields."""

    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[QuestionKind] = mapped_column(str_enum(QuestionKind), index=True)
    source: Mapped[str] = mapped_column(String(120))
    title: Mapped[str | None] = mapped_column(String(200))
    topics: Mapped[list[str]] = mapped_column(JSON, default=list)  # normalised kebab-case tags
    difficulty: Mapped[int] = mapped_column(default=3)
    outcome: Mapped[QuestionOutcome] = mapped_column(str_enum(QuestionOutcome))
    time_minutes: Mapped[float | None] = mapped_column(Float)
    language: Mapped[str | None] = mapped_column(String(20))
    insight: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(String(500))
    logged_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc, index=True)
    day_key: Mapped[str] = mapped_column(String(10), index=True)
    # Plain nullable int (deliberately no FK: review_items.question_id already points here and a
    # second FK would be circular). The service keeps it in sync with the ReviewItem row.
    review_item_id: Mapped[int | None] = mapped_column()

    review_item: Mapped[ReviewItem | None] = relationship(
        back_populates="question", cascade="all, delete-orphan", uselist=False
    )


class ReviewItem(Base):
    """SM-2 scheduling state for one question (at most one item per question)."""

    __tablename__ = "review_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), unique=True
    )
    ease: Mapped[float] = mapped_column(Float, default=2.5)
    interval_days: Mapped[int] = mapped_column(default=1)
    due_day: Mapped[str] = mapped_column(String(10), index=True)
    reps: Mapped[int] = mapped_column(default=0)
    lapses: Mapped[int] = mapped_column(default=0)
    last_result: Mapped[ReviewResult | None] = mapped_column(str_enum(ReviewResult))
    last_reviewed_day: Mapped[str | None] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)

    question: Mapped[Question] = relationship(back_populates="review_item")
    logs: Mapped[list[ReviewLog]] = relationship(
        back_populates="review_item", cascade="all, delete-orphan", passive_deletes=True
    )


class ReviewLog(Base):
    """One row per review() call; history for analytics."""

    __tablename__ = "review_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    review_item_id: Mapped[int] = mapped_column(
        ForeignKey("review_items.id", ondelete="CASCADE"), index=True
    )
    question_id: Mapped[int] = mapped_column()
    result: Mapped[ReviewResult] = mapped_column(str_enum(ReviewResult))
    time_minutes: Mapped[float | None] = mapped_column(Float)
    note: Mapped[str | None] = mapped_column(Text)
    ease_after: Mapped[float] = mapped_column(Float)
    interval_after: Mapped[int] = mapped_column()
    day_key: Mapped[str] = mapped_column(String(10), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)

    review_item: Mapped[ReviewItem] = relationship(back_populates="logs")
