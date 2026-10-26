"""Planner service — public interface. Manual plans M1; rule-based generation M2.

Depends on: sessions (start/complete), practice (due reviews, counts), tracks (weights, targets),
habits (checked count), applications (deadlines, sent count), profile (best hours) — via their
`service` modules only.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.core.clock import DayKey
from backend.core.events import EventBus
from backend.modules.planner import schemas


class PlannerService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- M1 ---------------------------------------------------------------------
    def get_plan(self, day_key: DayKey | None = None) -> schemas.PlanOut | None:
        raise NotImplementedError("planner.get_plan: M1")

    def save_plan(self, data: schemas.PlanSave) -> schemas.PlanOut:
        """Upsert the day's plan. Blocks are re-ordered by start_time. Publishes PlanCreated."""
        raise NotImplementedError("planner.save_plan: M1")

    def next_block(self, day_key: DayKey | None = None) -> schemas.NextBlock:
        """First block with status planned, by start_time (the 'Start next block' target)."""
        raise NotImplementedError("planner.next_block: M1")

    def start_block(self, block_id: int) -> schemas.BlockOut:
        """Calls sessions.start with the block's action as intention. Publishes BlockStarted."""
        raise NotImplementedError("planner.start_block: M1")

    def skip_block(self, block_id: int, data: schemas.SkipRequest) -> schemas.BlockOut:
        """Honest skip: reason required. Publishes BlockSkipped."""
        raise NotImplementedError("planner.skip_block: M1")

    def smallest_next_action(
        self, block_id: int, data: schemas.SmallestNextAction
    ) -> schemas.BlockOut:
        """Inserts a short block before the stuck one and (optionally) starts it."""
        raise NotImplementedError("planner.smallest_next_action: M1")

    def mvd_status(self, day_key: DayKey | None = None) -> schemas.MvdStatus:
        """Minimum viable day: prefs['minimum_viable_day'] vs practice/habits/sessions actuals."""
        raise NotImplementedError("planner.mvd_status: M1")

    def completion_stats(self, start: DayKey, end: DayKey) -> schemas.CompletionStats:
        raise NotImplementedError("planner.completion_stats: M1")

    # --- M2 ---------------------------------------------------------------------
    def generate_draft(self, data: schemas.GenerateRequest) -> schemas.PlanOut:
        """Rule-based draft: tier weights × weekly-target deficit, due reviews, deadlines, budget,
        best focus hours for Tier 1, protected Tier 3 minutes. Source = RULE, status = DRAFT."""
        raise NotImplementedError("planner.generate_draft: M2")


def register_events(bus: EventBus) -> None:
    """Subscribes to SessionCompleted to mark the linked block done/partial. M1."""
    return None
