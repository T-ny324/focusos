"""Braingym service — public interface. M2."""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.core.clock import DayKey
from backend.modules.braingym import schemas


class BraingymService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def log_solve(self, data: schemas.SolveCreate) -> schemas.SolveOut:
        """Publishes CubeSolveLogged."""
        raise NotImplementedError("braingym.log_solve: M2")

    def delete_solve(self, solve_id: int) -> None:
        raise NotImplementedError("braingym.delete_solve: M2")

    def list_solves(self, event: str = "333", limit: int = 100) -> list[schemas.SolveOut]:
        raise NotImplementedError("braingym.list_solves: M2")

    def solve_stats(self, event: str = "333") -> schemas.SolveStats:
        """WCA-style aoN: drop best and worst, mean of the rest. DNF is worst; 2+ DNFs → None."""
        raise NotImplementedError("braingym.solve_stats: M2")

    def list_algorithms(self) -> list[schemas.AlgorithmOut]:
        raise NotImplementedError("braingym.list_algorithms: M2")

    def create_algorithm(self, data: schemas.AlgorithmCreate) -> schemas.AlgorithmOut:
        raise NotImplementedError("braingym.create_algorithm: M2")

    def update_algorithm(
        self, algorithm_id: int, data: schemas.AlgorithmCreate
    ) -> schemas.AlgorithmOut:
        raise NotImplementedError("braingym.update_algorithm: M2")

    def log_chess(self, data: schemas.ChessEntryCreate) -> schemas.ChessEntryOut:
        """Publishes ChessEntryLogged."""
        raise NotImplementedError("braingym.log_chess: M2")

    def list_chess(self, limit: int = 100) -> list[schemas.ChessEntryOut]:
        raise NotImplementedError("braingym.list_chess: M2")

    def chess_summary(self) -> schemas.ChessSummary:
        raise NotImplementedError("braingym.chess_summary: M2")

    def minutes_on_day(self, day_key: DayKey) -> int:
        raise NotImplementedError("braingym.minutes_on_day: M2")
