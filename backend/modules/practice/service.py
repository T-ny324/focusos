"""Practice service — public interface. Logging + stats in M1; spaced repetition in M2."""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.core.clock import DayKey
from backend.core.types import QuestionKind
from backend.modules.practice import schemas


class PracticeService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- M1 ---------------------------------------------------------------------
    def log_question(self, data: schemas.QuestionCreate) -> schemas.QuestionOut:
        """Publishes QuestionLogged. (M2: failed/hint outcomes also create a ReviewItem.)"""
        raise NotImplementedError("practice.log_question: M1")

    def update_question(
        self, question_id: int, data: schemas.QuestionCreate
    ) -> schemas.QuestionOut:
        raise NotImplementedError("practice.update_question: M1")

    def delete_question(self, question_id: int) -> None:
        raise NotImplementedError("practice.delete_question: M1")

    def list_questions(
        self,
        *,
        start: DayKey | None = None,
        end: DayKey | None = None,
        kind: QuestionKind | None = None,
        limit: int = 200,
    ) -> list[schemas.QuestionOut]:
        raise NotImplementedError("practice.list_questions: M1")

    def quick_defaults(self, kind: QuestionKind | None = None) -> schemas.QuickDefaults:
        raise NotImplementedError("practice.quick_defaults: M1")

    def tag_autocomplete(
        self, prefix: str, kind: QuestionKind | None = None, limit: int = 10
    ) -> list[str]:
        raise NotImplementedError("practice.tag_autocomplete: M1")

    def today(self, day_key: DayKey | None = None) -> schemas.TodayPractice:
        raise NotImplementedError("practice.today: M1")

    def counts_by_kind(self, day_key: DayKey) -> dict[QuestionKind, int]:
        """Used by planner MVD status."""
        raise NotImplementedError("practice.counts_by_kind: M1")

    def topic_stats(
        self, *, start: DayKey | None = None, end: DayKey | None = None
    ) -> list[schemas.TopicStat]:
        raise NotImplementedError("practice.topic_stats: M1")

    def accuracy_trend(self, weeks: int = 12) -> list[schemas.AccuracyTrendPoint]:
        raise NotImplementedError("practice.accuracy_trend: M1")

    # --- M2: spaced repetition (SM-2) ------------------------------------------
    def due_reviews(
        self, day_key: DayKey | None = None, limit: int = 50
    ) -> list[schemas.ReviewItemOut]:
        raise NotImplementedError("practice.due_reviews: M2")

    def review(self, item_id: int, data: schemas.ReviewRequest) -> schemas.ReviewItemOut:
        """Publishes ReviewItemReviewed."""
        raise NotImplementedError("practice.review: M2")

    def enqueue(self, question_id: int) -> schemas.ReviewItemOut:
        raise NotImplementedError("practice.enqueue: M2")
