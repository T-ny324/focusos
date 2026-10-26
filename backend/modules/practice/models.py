from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.clock import now_utc
from backend.core.db import Base, UTCDateTime, str_enum
from backend.core.types import QuestionKind, QuestionOutcome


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
    # M2: FK to the review_items table once it exists. Plain nullable int until then.
    review_item_id: Mapped[int | None] = mapped_column()
