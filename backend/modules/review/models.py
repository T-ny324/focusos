from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.clock import now_utc
from backend.core.db import Base, UTCDateTime


class DayReview(Base):
    """One row per logical day: the morning plan and the evening shutdown ritual.

    `top3` / `top3_tomorrow` are JSON lists and are never NULL (default empty list). Always assign
    a fresh list when changing them — in-place mutation of a JSON column is not change-tracked.
    """

    __tablename__ = "day_reviews"

    day_key: Mapped[str] = mapped_column(String(10), primary_key=True)

    # morning plan
    morning_done_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    top3: Mapped[list[str]] = mapped_column(JSON, default=list)
    energy: Mapped[int | None] = mapped_column()

    # evening shutdown
    shutdown_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    rating: Mapped[int | None] = mapped_column()
    lesson: Mapped[str | None] = mapped_column(Text)
    top3_tomorrow: Mapped[list[str]] = mapped_column(JSON, default=list)
    notes: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now_utc, onupdate=now_utc)
