"""ORM models for the sessions module. Every timestamp is an aware-UTC `UTCDateTime`.

`track_key` is a plain string and `plan_block_id` an opaque int: sessions is a leaf module and
carries no foreign keys into other modules.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.clock import now_utc
from backend.core.db import Base, UTCDateTime, str_enum
from backend.core.types import PresetKind, SessionOutcome, SessionState
from backend.modules.sessions.schemas import TimerPreset


class FocusSession(Base):
    __tablename__ = "focus_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    track_key: Mapped[str] = mapped_column(String(64), index=True)
    intention: Mapped[str] = mapped_column(String(300))
    preset_kind: Mapped[PresetKind] = mapped_column(
        str_enum(PresetKind), default=PresetKind.DEEPWORK
    )
    work_minutes: Mapped[int | None] = mapped_column()
    break_minutes: Mapped[int | None] = mapped_column()
    plan_block_id: Mapped[int | None] = mapped_column(index=True)
    day_key: Mapped[str] = mapped_column(String(10), index=True)
    state: Mapped[SessionState] = mapped_column(
        str_enum(SessionState), default=SessionState.RUNNING, index=True
    )
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    paused_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    paused_seconds: Mapped[int] = mapped_column(default=0)
    planned_minutes: Mapped[int | None] = mapped_column()
    actual_minutes: Mapped[int | None] = mapped_column()
    interruptions: Mapped[int] = mapped_column(default=0)
    focus_rating: Mapped[int | None] = mapped_column()
    outcome: Mapped[SessionOutcome | None] = mapped_column(str_enum(SessionOutcome))
    notes: Mapped[str | None] = mapped_column(Text)

    distractions: Mapped[list[Distraction]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="[Distraction.at, Distraction.id]",
    )

    @property
    def preset(self) -> TimerPreset:
        """The three preset columns as one object, so `SessionOut.model_validate(row)` works."""
        return TimerPreset(
            kind=self.preset_kind, work_minutes=self.work_minutes, break_minutes=self.break_minutes
        )

    @property
    def is_open(self) -> bool:
        """Running or paused: the one session the timer is showing."""
        return self.state in (SessionState.RUNNING, SessionState.PAUSED)


class Distraction(Base):
    __tablename__ = "distractions"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("focus_sessions.id", ondelete="CASCADE"), index=True
    )
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
    note: Mapped[str] = mapped_column(String(200))

    session: Mapped[FocusSession] = relationship(back_populates="distractions")
