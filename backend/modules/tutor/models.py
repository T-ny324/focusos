from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.clock import now_utc
from backend.core.db import Base, UTCDateTime, str_enum
from backend.modules.tutor.enums import TutorArea, TutorResult, TutorSessionMode


class TutorTopic(Base):
    __tablename__ = "tutor_topics"
    __table_args__ = (UniqueConstraint("area", "slug", name="uq_tutor_topic_area_slug"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    area: Mapped[TutorArea] = mapped_column(str_enum(TutorArea))
    name: Mapped[str] = mapped_column(String(80))
    slug: Mapped[str] = mapped_column(String(80))
    sort_order: Mapped[int] = mapped_column(default=0)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)


class TutorSession(Base):
    __tablename__ = "tutor_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    mode: Mapped[TutorSessionMode] = mapped_column(str_enum(TutorSessionMode))
    goal: Mapped[str] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    day_key: Mapped[str] = mapped_column(String(10))
    gains: Mapped[str | None] = mapped_column(Text)
    habits_observed: Mapped[str | None] = mapped_column(Text)
    next_session_plan: Mapped[list[str]] = mapped_column(JSON, default=list)
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    imported: Mapped[bool] = mapped_column(default=False)
    # The planner block this session was started for (opaque int: no FK across modules; the
    # planner reads it back through `TutorService.sessions_for_blocks`).
    plan_block_id: Mapped[int | None] = mapped_column(index=True)


class TutorAttempt(Base):
    __tablename__ = "tutor_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("tutor_sessions.id", ondelete="CASCADE"), index=True
    )
    topic_id: Mapped[int] = mapped_column(ForeignKey("tutor_topics.id"), index=True)
    area: Mapped[TutorArea] = mapped_column(str_enum(TutorArea))
    item: Mapped[str] = mapped_column(String(300))
    is_variant_of: Mapped[int | None] = mapped_column(
        ForeignKey("tutor_attempts.id", ondelete="SET NULL")
    )
    result: Mapped[TutorResult] = mapped_column(str_enum(TutorResult))
    hint_rung: Mapped[int] = mapped_column(default=0)
    time_seconds: Mapped[int | None]
    target_seconds: Mapped[int]
    error_tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    notes: Mapped[str | None] = mapped_column(Text)
    attempted_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc, index=True)
    day_key: Mapped[str] = mapped_column(String(10), index=True)
    interval_days: Mapped[int]
    next_due: Mapped[str] = mapped_column(String(10), index=True)
    superseded_by: Mapped[int | None]
    question_id: Mapped[int | None]

    session: Mapped[TutorSession] = relationship()
    topic: Mapped[TutorTopic] = relationship()


class TutorMastery(Base):
    __tablename__ = "tutor_mastery"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int] = mapped_column(
        ForeignKey("tutor_topics.id", ondelete="CASCADE"), unique=True
    )
    level: Mapped[int] = mapped_column(default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    last_seen: Mapped[str | None] = mapped_column(String(10))
    next_due: Mapped[str | None] = mapped_column(String(10))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)


class TutorHabitNote(Base):
    __tablename__ = "tutor_habit_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
