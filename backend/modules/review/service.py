"""Review service — public interface. Daily rituals M1; weekly review M3."""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.core.clock import DayKey, WeekKey
from backend.modules.review import schemas


class ReviewService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- M1 ---------------------------------------------------------------------
    def day_review(self, day_key: DayKey | None = None) -> schemas.DayReviewOut:
        """Always returns a row (created on first read); top3 pre-filled from yesterday."""
        raise NotImplementedError("review.day_review: M1")

    def morning_plan(
        self, data: schemas.MorningPlanRequest, day_key: DayKey | None = None
    ) -> schemas.DayReviewOut:
        """Publishes MorningPlanDone."""
        raise NotImplementedError("review.morning_plan: M1")

    def shutdown(
        self, data: schemas.ShutdownRequest, day_key: DayKey | None = None
    ) -> schemas.DayReviewOut:
        """Publishes DayShutdown (CoachAgent listens). Triggers a backup."""
        raise NotImplementedError("review.shutdown: M1")

    def recent(self, days: int = 14) -> list[schemas.DayReviewOut]:
        raise NotImplementedError("review.recent: M1")

    # --- M3 ---------------------------------------------------------------------
    def weekly_summary(self, week_key: WeekKey | None = None) -> schemas.WeeklySummaryOut:
        raise NotImplementedError("review.weekly_summary: M3")

    def complete_weekly(
        self, data: schemas.WeeklyTargetsRequest, week_key: WeekKey | None = None
    ) -> schemas.WeeklyReviewOut:
        """Applies targets/weights via tracks.update_track. Publishes WeeklyReviewCompleted."""
        raise NotImplementedError("review.complete_weekly: M3")
