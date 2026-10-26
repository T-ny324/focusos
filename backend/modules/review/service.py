"""Review service — public interface. Daily rituals M1; weekly review M3.

Rules (see README):
- `day_review` is get-or-create. A newly created row pre-fills `top3` from yesterday's
  `top3_tomorrow` as a draft (`morning_done_at` stays None).
- `morning_plan` / `shutdown` replace values on re-submit and refresh their timestamp.
- `shutdown` commits, publishes `DayShutdown`, then calls `backup_now()`; a backup failure is
  logged and never fails the request.

`now_utc`, `today_key` and `backup_now` are imported by name so tests can monkeypatch them on
this module.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.backup import backup_now
from backend.core.clock import DayKey, WeekKey, now_utc, parse_day_key, shift_day, today_key
from backend.core.domain_events import DayShutdown, MorningPlanDone
from backend.core.events import bus
from backend.modules.review import schemas
from backend.modules.review.models import DayReview

logger = logging.getLogger(__name__)


def clean_items(items: Iterable[str]) -> list[str]:
    """Trim each entry and drop the empty ones. Order is preserved."""
    return [stripped for item in items if (stripped := item.strip())]


def _to_out(row: DayReview) -> schemas.DayReviewOut:
    """Build the output explicitly so the list fields are never null."""
    return schemas.DayReviewOut(
        day_key=row.day_key,
        morning_done_at=row.morning_done_at,
        top3=list(row.top3 or []),
        energy=row.energy,
        shutdown_at=row.shutdown_at,
        rating=row.rating,
        lesson=row.lesson,
        top3_tomorrow=list(row.top3_tomorrow or []),
        notes=row.notes,
    )


class ReviewService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- helpers ----------------------------------------------------------------
    @staticmethod
    def _resolve_day(day_key: DayKey | None) -> DayKey:
        """None → today. Anything else must be a valid ISO date (ValueError otherwise)."""
        if day_key is None:
            return today_key()
        parse_day_key(day_key)
        return day_key

    def _prefill_top3(self, day_key: DayKey) -> list[str]:
        """Yesterday's `top3_tomorrow`, if that row exists and has entries."""
        previous = self.session.get(DayReview, shift_day(day_key, -1))
        if previous is None or not previous.top3_tomorrow:
            return []
        return list(previous.top3_tomorrow)

    def _get_or_create(self, day_key: DayKey) -> DayReview:
        """Returns the day's row, adding a new one to the session (uncommitted) if missing."""
        row = self.session.get(DayReview, day_key)
        if row is None:
            row = DayReview(day_key=day_key, top3=self._prefill_top3(day_key), top3_tomorrow=[])
            self.session.add(row)
        return row

    # --- M1 ---------------------------------------------------------------------
    def day_review(self, day_key: DayKey | None = None) -> schemas.DayReviewOut:
        """Always returns a row (created on first read); top3 pre-filled from yesterday."""
        key = self._resolve_day(day_key)
        row = self._get_or_create(key)
        self.session.commit()
        return _to_out(row)

    def morning_plan(
        self, data: schemas.MorningPlanRequest, day_key: DayKey | None = None
    ) -> schemas.DayReviewOut:
        """Publishes MorningPlanDone."""
        key = self._resolve_day(day_key)
        row = self._get_or_create(key)
        stamp = now_utc()
        row.top3 = clean_items(data.top3)
        row.energy = data.energy
        row.morning_done_at = stamp
        row.updated_at = stamp
        self.session.commit()
        bus.publish(MorningPlanDone(day_key=key, top3=tuple(row.top3)))
        return _to_out(row)

    def shutdown(
        self, data: schemas.ShutdownRequest, day_key: DayKey | None = None
    ) -> schemas.DayReviewOut:
        """Publishes DayShutdown (CoachAgent listens). Triggers a backup."""
        key = self._resolve_day(day_key)
        lesson = data.lesson.strip()
        if not lesson:
            raise ValueError("lesson is required")
        notes = data.notes.strip() if data.notes else None
        row = self._get_or_create(key)
        stamp = now_utc()
        row.rating = data.rating
        row.lesson = lesson
        row.top3_tomorrow = clean_items(data.top3_tomorrow)
        row.notes = notes or None
        row.shutdown_at = stamp
        row.updated_at = stamp
        self.session.commit()
        bus.publish(
            DayShutdown(
                day_key=key,
                rating=row.rating,
                lesson=lesson,
                top3_tomorrow=tuple(row.top3_tomorrow),
            )
        )
        try:
            backup_now()
        except Exception:
            logger.exception("post-shutdown backup failed for %s", key)
        return _to_out(row)

    def recent(self, days: int = 14) -> list[schemas.DayReviewOut]:
        """Rows within the last `days` days ending today (inclusive), newest first."""
        if days < 1:
            return []
        end = today_key()
        start = shift_day(end, -(days - 1))
        stmt = (
            select(DayReview)
            .where(DayReview.day_key >= start, DayReview.day_key <= end)
            .order_by(DayReview.day_key.desc())
        )
        return [_to_out(row) for row in self.session.scalars(stmt).all()]

    # --- M3 ---------------------------------------------------------------------
    def weekly_summary(self, week_key: WeekKey | None = None) -> schemas.WeeklySummaryOut:
        raise NotImplementedError("review.weekly_summary: M3")

    def complete_weekly(
        self, data: schemas.WeeklyTargetsRequest, week_key: WeekKey | None = None
    ) -> schemas.WeeklyReviewOut:
        """Applies targets/weights via tracks.update_track. Publishes WeeklyReviewCompleted."""
        raise NotImplementedError("review.complete_weekly: M3")
