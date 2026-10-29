"""Public schemas for braingym (Rubik's cube timer + chess log). M2."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from backend.core.clock import DayKey
from backend.core.types import ChessEntryKind, CubePenalty


class SolveCreate(BaseModel):
    time_ms: int = Field(ge=0)
    penalty: CubePenalty = CubePenalty.NONE
    scramble: str | None = None
    event: str = Field(default="333", max_length=10)
    notes: str | None = None


class SolveOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    time_ms: int
    penalty: CubePenalty
    effective_ms: int | None  # None for DNF
    scramble: str | None
    event: str
    notes: str | None
    solved_at: datetime
    day_key: DayKey


class SolvePenaltyUpdate(BaseModel):
    penalty: CubePenalty


class SolveStats(BaseModel):
    """ao5/ao12 trim the best and worst solve (<= 1 DNF); ao100 trims ceil(5%) = 5 from each end
    (<= 5 DNFs). aoN is None when fewer than N solves or too many DNFs."""

    event: str
    count: int
    best_ms: int | None
    mean_ms: int | None
    ao5_ms: int | None
    ao12_ms: int | None
    ao100_ms: int | None
    today_count: int
    dnf_count: int
    best_ao5_ms: int | None
    best_ao12_ms: int | None


class AlgorithmCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    group: str = Field(default="PLL", max_length=20, description="OLL / PLL / F2L / other")
    notation: str = Field(min_length=1, max_length=200)
    learned: bool = False
    notes: str | None = None


class AlgorithmOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    group: str
    notation: str
    learned: bool
    notes: str | None
    learned_at: datetime | None


class ChessEntryCreate(BaseModel):
    kind: ChessEntryKind
    result: str | None = Field(default=None, description="win / loss / draw for games")
    color: str | None = None
    opening: str | None = None
    time_control: str | None = None
    puzzles_count: int | None = Field(default=None, ge=0)
    rating: int | None = Field(default=None, ge=0)
    minutes: int = Field(default=0, ge=0)
    url: str | None = None
    notes: str | None = None


class ChessEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: ChessEntryKind
    result: str | None
    color: str | None
    opening: str | None
    time_control: str | None
    puzzles_count: int | None
    rating: int | None
    minutes: int
    url: str | None
    notes: str | None
    logged_at: datetime
    day_key: DayKey


class ChessSummary(BaseModel):
    games: int
    wins: int
    losses: int
    draws: int
    win_rate: float | None
    puzzles_total: int
    latest_rating: int | None
    openings_studied: list[str]
    minutes_total: int
