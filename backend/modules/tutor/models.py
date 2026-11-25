from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.clock import now_utc
from backend.core.db import Base, UTCDateTime, str_enum
from backend.modules.tutor.enums import (
    DEFAULT_TARGET_LEVEL,
    DEFAULT_TRACK_WEIGHT,
    TrackStatus,
    TutorResult,
    TutorSessionMode,
)


class TutorTrack(Base):
    """A learning track: a named, weighted group of topics. Archiving keeps everything."""

    __tablename__ = "tutor_tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    colour: Mapped[str | None] = mapped_column(String(16))
    icon: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[TrackStatus] = mapped_column(str_enum(TrackStatus), default=TrackStatus.ACTIVE)
    weight: Mapped[float] = mapped_column(default=DEFAULT_TRACK_WEIGHT)
    target_level: Mapped[int] = mapped_column(default=DEFAULT_TARGET_LEVEL)
    sort_order: Mapped[int] = mapped_column(default=0)
    # Priority track (`tracks.key`, opaque: no cross-module FK) that day plans and the practice
    # mirror file this track's work under; None = plans need an explicit track_key.
    plan_track_key: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    topics: Mapped[list[TutorTopic]] = relationship(
        back_populates="track", order_by="TutorTopic.sort_order, TutorTopic.id"
    )


class TutorTopic(Base):
    __tablename__ = "tutor_topics"
    __table_args__ = (UniqueConstraint("track_id", "slug", name="uq_tutor_topic_track_slug"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tutor_tracks.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    slug: Mapped[str] = mapped_column(String(80))
    sort_order: Mapped[int] = mapped_column(default=0)
    active: Mapped[bool] = mapped_column(default=True)
    """False = archived (kept with its mastery and attempts, excluded from progress)."""
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)

    track: Mapped[TutorTrack] = relationship(back_populates="topics")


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
