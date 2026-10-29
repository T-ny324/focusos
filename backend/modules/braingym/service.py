"""Braingym service — public interface (cube timer + algorithms, chess log). M2."""

from __future__ import annotations

import math
from statistics import mean

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.clock import DayKey, day_key_for, now_utc, today_key
from backend.core.domain_events import ChessEntryLogged, CubeSolveLogged
from backend.core.events import bus
from backend.core.types import ChessEntryKind, CubePenalty
from backend.modules.braingym import schemas
from backend.modules.braingym.models import ChessEntry, CubeAlgorithm, CubeSolve

CHESS_RESULTS = frozenset({"win", "loss", "draw"})


class SolveNotFoundError(LookupError):
    pass


class AlgorithmNotFoundError(LookupError):
    pass


class ChessEntryNotFoundError(LookupError):
    pass


def average_of(effective: list[int | None]) -> int | None:
    """WCA average of a window. Windows under 3 -> None. Trim t from each end (a DNF is the worst):
    t = 1 below 100 solves, t = ceil(0.05 * n) from 100 (5 for 100). More than t DNFs -> None;
    otherwise the rounded mean of what is left."""
    n = len(effective)
    if n < 3:
        return None
    trim = math.ceil(0.05 * n) if n >= 100 else 1
    dnfs = sum(1 for v in effective if v is None)
    if dnfs > trim:
        return None
    times = sorted(v for v in effective if v is not None)
    # the DNFs fill the top trim; the remaining top trim and the bottom trim drop real times
    kept = times[trim : len(times) - (trim - dnfs)]
    return round(mean(kept))


def _strip(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _solve_out(row: CubeSolve) -> schemas.SolveOut:
    return schemas.SolveOut(
        id=row.id,
        time_ms=row.time_ms,
        penalty=row.penalty,
        effective_ms=row.effective_ms,
        scramble=row.scramble,
        event=row.event,
        notes=row.notes,
        solved_at=row.solved_at,
        day_key=row.day_key,
    )


class BraingymService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- solves -------------------------------------------------------------

    def log_solve(self, data: schemas.SolveCreate) -> schemas.SolveOut:
        """Publishes CubeSolveLogged."""
        solved_at = now_utc()
        row = CubeSolve(
            time_ms=data.time_ms,
            penalty=data.penalty,
            scramble=_strip(data.scramble),
            event=data.event.strip() or "333",
            notes=_strip(data.notes),
            solved_at=solved_at,
            day_key=day_key_for(solved_at),
        )
        self.session.add(row)
        self.session.commit()
        bus.publish(CubeSolveLogged(solve_id=row.id, time_ms=row.time_ms, day_key=row.day_key))
        return _solve_out(row)

    def delete_solve(self, solve_id: int) -> None:
        row = self.session.get(CubeSolve, solve_id)
        if row is None:
            raise SolveNotFoundError(solve_id)
        self.session.delete(row)
        self.session.commit()

    def set_penalty(self, solve_id: int, penalty: CubePenalty) -> schemas.SolveOut:
        """Set a solve's penalty (none, +2, dnf). No event; solved_at and day_key are unchanged."""
        row = self.session.get(CubeSolve, solve_id)
        if row is None:
            raise SolveNotFoundError(solve_id)
        row.penalty = penalty
        self.session.commit()
        return _solve_out(row)

    def list_solves(self, event: str = "333", limit: int = 100) -> list[schemas.SolveOut]:
        limit = max(1, min(1000, limit))
        rows = self.session.scalars(
            select(CubeSolve)
            .where(CubeSolve.event == event)
            .order_by(CubeSolve.solved_at.desc(), CubeSolve.id.desc())
            .limit(limit)
        )
        return [_solve_out(r) for r in rows]

    def solve_stats(self, event: str = "333") -> schemas.SolveStats:
        """WCA-style aoN over the N most recent solves (see average_of: trim 1 each end, 5% for
        ao100). DNF is worst. best_aoN = best rolling window in chronological order."""
        rows = self.session.scalars(
            select(CubeSolve)
            .where(CubeSolve.event == event)
            .order_by(CubeSolve.solved_at, CubeSolve.id)
        ).all()
        eff = [r.effective_ms for r in rows]
        valid = [v for v in eff if v is not None]

        def current(n: int) -> int | None:
            return average_of(eff[-n:]) if len(eff) >= n else None

        def best(n: int) -> int | None:
            avgs = [
                a for i in range(len(eff) - n + 1) if (a := average_of(eff[i : i + n])) is not None
            ]
            return min(avgs) if avgs else None

        today = today_key()
        return schemas.SolveStats(
            event=event,
            count=len(rows),
            best_ms=min(valid) if valid else None,
            mean_ms=round(mean(valid)) if valid else None,
            ao5_ms=current(5),
            ao12_ms=current(12),
            ao100_ms=current(100),
            today_count=sum(1 for r in rows if r.day_key == today),
            dnf_count=sum(1 for e in eff if e is None),
            best_ao5_ms=best(5),
            best_ao12_ms=best(12),
        )

    # --- algorithms ---------------------------------------------------------

    def list_algorithms(self) -> list[schemas.AlgorithmOut]:
        rows = self.session.scalars(
            select(CubeAlgorithm).order_by(
                CubeAlgorithm.group, CubeAlgorithm.name, CubeAlgorithm.id
            )
        )
        return [schemas.AlgorithmOut.model_validate(r) for r in rows]

    def create_algorithm(self, data: schemas.AlgorithmCreate) -> schemas.AlgorithmOut:
        row = CubeAlgorithm(
            name=data.name.strip(),
            group=data.group.strip(),
            notation=data.notation.strip(),
            learned=data.learned,
            notes=_strip(data.notes),
            learned_at=now_utc() if data.learned else None,
        )
        self.session.add(row)
        self.session.commit()
        return schemas.AlgorithmOut.model_validate(row)

    def update_algorithm(
        self, algorithm_id: int, data: schemas.AlgorithmCreate
    ) -> schemas.AlgorithmOut:
        """Full replace (PUT). learned→True stamps learned_at once; learned→False clears it."""
        row = self.session.get(CubeAlgorithm, algorithm_id)
        if row is None:
            raise AlgorithmNotFoundError(algorithm_id)
        row.name = data.name.strip()
        row.group = data.group.strip()
        row.notation = data.notation.strip()
        row.notes = _strip(data.notes)
        if data.learned:
            if row.learned_at is None:
                row.learned_at = now_utc()
        else:
            row.learned_at = None
        row.learned = data.learned
        self.session.commit()
        return schemas.AlgorithmOut.model_validate(row)

    def delete_algorithm(self, algorithm_id: int) -> None:
        row = self.session.get(CubeAlgorithm, algorithm_id)
        if row is None:
            raise AlgorithmNotFoundError(algorithm_id)
        self.session.delete(row)
        self.session.commit()

    # --- chess --------------------------------------------------------------

    def log_chess(self, data: schemas.ChessEntryCreate) -> schemas.ChessEntryOut:
        """Publishes ChessEntryLogged. A game needs result win/loss/draw (else ValueError)."""
        result: str | None = None
        puzzles_count: int | None = None
        color = _strip(data.color)
        if data.kind == ChessEntryKind.GAME:
            result = (_strip(data.result) or "").lower()
            if result not in CHESS_RESULTS:
                raise ValueError("a game needs result win, loss or draw")
        elif data.kind == ChessEntryKind.PUZZLES:
            puzzles_count = data.puzzles_count if data.puzzles_count is not None else 0
        logged_at = now_utc()
        row = ChessEntry(
            kind=data.kind,
            result=result,
            color=color.lower() if color else None,
            opening=_strip(data.opening),
            time_control=_strip(data.time_control),
            puzzles_count=puzzles_count,
            rating=data.rating,
            minutes=data.minutes,
            url=_strip(data.url),
            notes=_strip(data.notes),
            logged_at=logged_at,
            day_key=day_key_for(logged_at),
        )
        self.session.add(row)
        self.session.commit()
        bus.publish(
            ChessEntryLogged(
                entry_id=row.id, kind=row.kind.value, minutes=row.minutes, day_key=row.day_key
            )
        )
        return schemas.ChessEntryOut.model_validate(row)

    def delete_chess(self, entry_id: int) -> None:
        row = self.session.get(ChessEntry, entry_id)
        if row is None:
            raise ChessEntryNotFoundError(entry_id)
        self.session.delete(row)
        self.session.commit()

    def list_chess(self, limit: int = 100) -> list[schemas.ChessEntryOut]:
        limit = max(1, min(1000, limit))
        rows = self.session.scalars(
            select(ChessEntry)
            .order_by(ChessEntry.logged_at.desc(), ChessEntry.id.desc())
            .limit(limit)
        )
        return [schemas.ChessEntryOut.model_validate(r) for r in rows]

    def chess_summary(self) -> schemas.ChessSummary:
        rows = self.session.scalars(
            select(ChessEntry).order_by(ChessEntry.logged_at.desc(), ChessEntry.id.desc())
        ).all()
        games = [r for r in rows if r.kind == ChessEntryKind.GAME]
        wins = sum(1 for r in games if r.result == "win")
        losses = sum(1 for r in games if r.result == "loss")
        draws = sum(1 for r in games if r.result == "draw")
        openings: list[str] = []
        for r in rows:  # newest first
            if r.opening and r.opening not in openings:
                openings.append(r.opening)
        return schemas.ChessSummary(
            games=len(games),
            wins=wins,
            losses=losses,
            draws=draws,
            win_rate=round(wins / len(games), 4) if games else None,
            puzzles_total=sum(r.puzzles_count or 0 for r in rows),
            latest_rating=next((r.rating for r in rows if r.rating is not None), None),
            openings_studied=openings[:10],
            minutes_total=sum(r.minutes for r in rows),
        )

    # --- cross-module read --------------------------------------------------

    def minutes_by_track(self, start: DayKey, end: DayKey) -> dict[str, int]:
        """{"chess": minutes, "cube": minutes} over an inclusive day-key range (zeros omitted).
        Cube minutes = round-half-up(sum of solve time_ms / 60000). Used by the planner."""
        chess = self.session.scalar(
            select(func.coalesce(func.sum(ChessEntry.minutes), 0)).where(
                ChessEntry.day_key >= start, ChessEntry.day_key <= end
            )
        )
        solve_ms = self.session.scalar(
            select(func.coalesce(func.sum(CubeSolve.time_ms), 0)).where(
                CubeSolve.day_key >= start, CubeSolve.day_key <= end
            )
        )
        out: dict[str, int] = {}
        if chess:
            out["chess"] = int(chess)
        cube = (int(solve_ms or 0) + 30000) // 60000
        if cube:
            out["cube"] = cube
        return out

    def minutes_on_day(self, day_key: DayKey) -> int:
        """Chess minutes that day + round(solve time / 60000): a solve's time counts as practice."""
        chess = self.session.scalar(
            select(func.coalesce(func.sum(ChessEntry.minutes), 0)).where(
                ChessEntry.day_key == day_key
            )
        )
        solve_ms = self.session.scalar(
            select(func.coalesce(func.sum(CubeSolve.time_ms), 0)).where(
                CubeSolve.day_key == day_key
            )
        )
        return int(chess or 0) + (int(solve_ms or 0) + 30000) // 60000  # half-up
