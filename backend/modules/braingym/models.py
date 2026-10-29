from __future__ import annotations

from datetime import datetime

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.clock import now_utc
from backend.core.db import Base, UTCDateTime, str_enum
from backend.core.types import ChessEntryKind, CubePenalty


class CubeSolve(Base):
    __tablename__ = "cube_solves"

    id: Mapped[int] = mapped_column(primary_key=True)
    time_ms: Mapped[int]
    penalty: Mapped[CubePenalty] = mapped_column(str_enum(CubePenalty), default=CubePenalty.NONE)
    scramble: Mapped[str | None] = mapped_column(String(200))
    event: Mapped[str] = mapped_column(String(10), index=True, default="333")
    notes: Mapped[str | None] = mapped_column(Text)
    solved_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True, default=now_utc)
    day_key: Mapped[str] = mapped_column(String(10), index=True)

    @property
    def effective_ms(self) -> int | None:
        if self.penalty == CubePenalty.DNF:
            return None
        if self.penalty == CubePenalty.PLUS2:
            return self.time_ms + 2000
        return self.time_ms


class CubeAlgorithm(Base):
    __tablename__ = "cube_algorithms"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    group: Mapped[str] = mapped_column("alg_group", String(20))  # `group` is reserved in SQL
    notation: Mapped[str] = mapped_column(String(200))
    learned: Mapped[bool] = mapped_column(default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    learned_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class ChessEntry(Base):
    __tablename__ = "chess_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[ChessEntryKind] = mapped_column(str_enum(ChessEntryKind))
    result: Mapped[str | None] = mapped_column(String(10))
    color: Mapped[str | None] = mapped_column(String(10))
    opening: Mapped[str | None] = mapped_column(String(80))
    time_control: Mapped[str | None] = mapped_column(String(20))
    puzzles_count: Mapped[int | None]
    rating: Mapped[int | None]
    minutes: Mapped[int] = mapped_column(default=0)
    url: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(Text)
    logged_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True, default=now_utc)
    day_key: Mapped[str] = mapped_column(String(10), index=True)
