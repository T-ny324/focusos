"""Practice service — public interface. Logging + stats in M1; spaced repetition in M2.

Other modules import only this file and `schemas.py`. Timestamps are aware UTC; `day_key` is
written at insert/update time from `logged_at` (04:00 Europe/London rollover, see core.clock).
`now_utc` is imported by name so tests can monkeypatch `backend.modules.practice.service.now_utc`.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.core.clock import (
    DayKey,
    WeekKey,
    day_key_for,
    ensure_utc,
    now_utc,
    shift_day,
    week_bounds,
    week_key_for,
)
from backend.core.domain_events import QuestionLogged, ReviewItemReviewed
from backend.core.events import bus
from backend.core.types import QuestionKind, QuestionOutcome, ReviewResult
from backend.modules.practice import schemas
from backend.modules.practice.models import Question, ReviewItem, ReviewLog
from backend.modules.practice.topics import normalise_topic, normalise_topics

MAX_LIST_LIMIT = 1000
MAX_DUE_LIMIT = 500
MIN_EASE = 1.3
START_EASE = 2.5
_QUALITY = {
    ReviewResult.AGAIN: 1,
    ReviewResult.HARD: 3,
    ReviewResult.GOOD: 4,
    ReviewResult.EASY: 5,
}
_NEEDS_REVIEW = (QuestionOutcome.FAILED, QuestionOutcome.HINT)
RECENT_SOURCES = 8
RECENT_TOPICS = 12
DEFAULT_KIND = QuestionKind.PROBABILITY

_KIND_ORDER = {kind: i for i, kind in enumerate(QuestionKind)}


class QuestionNotFoundError(LookupError):
    """Raised for an unknown question id. The router turns it into a 404."""

    def __init__(self, question_id: int) -> None:
        super().__init__(f"question {question_id} not found")
        self.question_id = question_id


def _today() -> DayKey:
    """Current logical day; goes through the module-level `now_utc` so tests can freeze it."""
    return day_key_for(now_utc())


class ReviewItemNotFoundError(LookupError):
    """Raised for an unknown review item id. The router turns it into a 404."""

    def __init__(self, item_id: int) -> None:
        super().__init__(f"review item {item_id} not found")
        self.item_id = item_id


class PracticeService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- M1: logging --------------------------------------------------------------
    def log_question(self, data: schemas.QuestionCreate) -> schemas.QuestionOut:
        """Publishes QuestionLogged. Failed/hint outcomes also create a ReviewItem due tomorrow."""
        logged_at = ensure_utc(data.logged_at) if data.logged_at is not None else now_utc()
        row = Question(**self._payload(data, logged_at))
        self.session.add(row)
        if data.auto_enqueue and row.outcome in _NEEDS_REVIEW:
            self._create_item(row)
        self.session.commit()
        out = schemas.QuestionOut.model_validate(row)
        bus.publish(
            QuestionLogged(
                question_id=row.id,
                kind=row.kind,
                topics=tuple(row.topics),
                difficulty=row.difficulty,
                outcome=row.outcome,
                time_minutes=row.time_minutes,
                day_key=row.day_key,
            )
        )
        return out

    def update_question(
        self, question_id: int, data: schemas.QuestionCreate
    ) -> schemas.QuestionOut:
        """PUT semantics: every field is replaced and `day_key` recomputed. No event.

        `logged_at` omitted from the body keeps the row's original timestamp — resetting it to
        "now" would silently move an old question into today's stats."""
        row = self._get(question_id)
        logged_at = ensure_utc(data.logged_at) if data.logged_at is not None else row.logged_at
        for field, value in self._payload(data, logged_at).items():
            setattr(row, field, value)
        if data.auto_enqueue and row.outcome in _NEEDS_REVIEW and row.review_item is None:
            self._create_item(row)
        self.session.commit()
        return schemas.QuestionOut.model_validate(row)

    def delete_question(self, question_id: int) -> None:
        row = self._get(question_id)
        self.session.delete(row)
        self.session.commit()

    def list_questions(
        self,
        *,
        start: DayKey | None = None,
        end: DayKey | None = None,
        kind: QuestionKind | None = None,
        limit: int = 200,
    ) -> list[schemas.QuestionOut]:
        """Newest first. `start`/`end` are inclusive day keys. `limit` is capped at 1000."""
        stmt = select(Question).order_by(Question.logged_at.desc(), Question.id.desc())
        if start is not None:
            stmt = stmt.where(Question.day_key >= start)
        if end is not None:
            stmt = stmt.where(Question.day_key <= end)
        if kind is not None:
            stmt = stmt.where(Question.kind == kind)
        stmt = stmt.limit(max(1, min(limit, MAX_LIST_LIMIT)))
        return [schemas.QuestionOut.model_validate(r) for r in self.session.scalars(stmt)]

    # --- M1: friction budget (log a question < 20 s) -------------------------------
    def quick_defaults(self, kind: QuestionKind | None = None) -> schemas.QuickDefaults:
        """Pre-fill for the quick-log form.

        kind: the requested kind, else the kind of the most recently logged question, else
        probability. source/language: those of the most recent question of that kind.
        recent_sources: up to 8 distinct sources of that kind, most recent first.
        recent_topics: up to 12 topics of that kind, by frequency then recency."""
        if kind is None:
            latest_kind = self.session.scalars(
                select(Question.kind).order_by(Question.logged_at.desc(), Question.id.desc())
            ).first()
            kind = latest_kind if latest_kind is not None else DEFAULT_KIND
        rows = self.session.execute(
            select(Question.source, Question.language, Question.topics)
            .where(Question.kind == kind)
            .order_by(Question.logged_at.desc(), Question.id.desc())
        ).all()
        sources: list[str] = []
        for source, _language, _topics in rows:
            if source not in sources:
                sources.append(source)
            if len(sources) == RECENT_SOURCES:
                break
        ranked = _rank_topics(topics for _source, _language, topics in rows)
        return schemas.QuickDefaults(
            kind=kind,
            source=rows[0].source if rows else None,
            language=rows[0].language if rows else None,
            recent_sources=sources,
            recent_topics=ranked[:RECENT_TOPICS],
        )

    def tag_autocomplete(
        self, prefix: str, kind: QuestionKind | None = None, limit: int = 10
    ) -> list[str]:
        """Topics starting with the normalised prefix (empty = all), most-used first, optionally
        restricted to one kind. Ties: most recently used, then alphabetical."""
        needle = normalise_topic(prefix)
        stmt = select(Question.topics).order_by(Question.logged_at.desc(), Question.id.desc())
        if kind is not None:
            stmt = stmt.where(Question.kind == kind)
        ranked = _rank_topics(self.session.scalars(stmt))
        return [t for t in ranked if t.startswith(needle)][: max(1, limit)]

    # --- M1: today / stats ------------------------------------------------------------
    def today(self, day_key: DayKey | None = None) -> schemas.TodayPractice:
        day_key = day_key or day_key_for(now_utc())
        rows = self.session.execute(
            select(Question.kind, Question.outcome).where(Question.day_key == day_key)
        ).all()
        by_kind = {kind: 0 for kind in QuestionKind}
        solved = 0
        for kind, outcome in rows:
            by_kind[kind] += 1
            if outcome == QuestionOutcome.SOLVED:
                solved += 1
        return schemas.TodayPractice(
            day_key=day_key,
            total=len(rows),
            by_kind=by_kind,
            solved=solved,
            failed_or_hint=len(rows) - solved,
            due_reviews=self.due_count(day_key),
        )

    def counts_by_kind(self, day_key: DayKey) -> dict[QuestionKind, int]:
        """Used by planner MVD status. Every kind is present (0 where empty)."""
        return self.today(day_key).by_kind

    def outcome_counts(
        self,
        *,
        kind: QuestionKind | None = None,
        start: DayKey | None = None,
        end: DayKey | None = None,
    ) -> dict[QuestionOutcome, int]:
        """Questions per outcome over an inclusive day-key range; every outcome is present (0 where
        empty). An aggregate query, so unlike `list_questions` it is never capped. Used by the
        profile stats radar for practice accuracy."""
        stmt = select(Question.outcome, func.count(Question.id)).group_by(Question.outcome)
        if kind is not None:
            stmt = stmt.where(Question.kind == kind)
        if start is not None:
            stmt = stmt.where(Question.day_key >= start)
        if end is not None:
            stmt = stmt.where(Question.day_key <= end)
        counts = {outcome: 0 for outcome in QuestionOutcome}
        for outcome, n in self.session.execute(stmt):
            counts[QuestionOutcome(outcome)] = int(n)
        return counts

    def topic_stats(
        self, *, start: DayKey | None = None, end: DayKey | None = None
    ) -> list[schemas.TopicStat]:
        """Per (topic, kind) over an inclusive day-key range, weakest first
        (accuracy ascending, then attempts descending)."""
        stmt = select(
            Question.topics,
            Question.kind,
            Question.outcome,
            Question.time_minutes,
            Question.day_key,
        )
        if start is not None:
            stmt = stmt.where(Question.day_key >= start)
        if end is not None:
            stmt = stmt.where(Question.day_key <= end)
        groups: dict[tuple[str, QuestionKind], _Agg] = {}
        for topics, kind, outcome, minutes, day_key in self.session.execute(stmt):
            for topic in topics:
                agg = groups.setdefault((topic, kind), _Agg())
                agg.add(outcome, minutes, day_key)
        stats = [
            schemas.TopicStat(
                topic=topic,
                kind=kind,
                attempts=agg.attempts,
                solved=agg.solved,
                accuracy=agg.accuracy,
                avg_minutes=agg.avg_minutes,
                last_attempt_day=agg.last_day,
            )
            for (topic, kind), agg in groups.items()
        ]
        stats.sort(key=lambda s: (s.accuracy, -s.attempts, s.topic, _KIND_ORDER[s.kind]))
        return stats

    def accuracy_trend(self, weeks: int = 12) -> list[schemas.AccuracyTrendPoint]:
        """Per ISO week x kind for the last `weeks` weeks ending with the current one; only
        weeks with attempts appear. Oldest first, kinds in enum order."""
        weeks = max(1, weeks)
        this_week = week_key_for(day_key_for(now_utc()))
        first_monday, last_sunday = week_bounds(this_week)
        window_start = shift_day(first_monday, -7 * (weeks - 1))
        stmt = select(
            Question.day_key, Question.kind, Question.outcome, Question.time_minutes
        ).where(Question.day_key >= window_start, Question.day_key <= last_sunday)
        groups: dict[tuple[WeekKey, QuestionKind], _Agg] = {}
        for day_key, kind, outcome, minutes in self.session.execute(stmt):
            groups.setdefault((week_key_for(day_key), kind), _Agg()).add(outcome, minutes, day_key)
        return [
            schemas.AccuracyTrendPoint(
                week_key=week_key,
                kind=kind,
                attempts=agg.attempts,
                accuracy=agg.accuracy,
                avg_minutes=agg.avg_minutes,
            )
            for (week_key, kind), agg in sorted(
                groups.items(), key=lambda kv: (kv[0][0], _KIND_ORDER[kv[0][1]])
            )
        ]

    # --- M2: spaced repetition (SM-2) ------------------------------------------
    def due_reviews(
        self, day_key: DayKey | None = None, limit: int = 50
    ) -> list[schemas.ReviewItemOut]:
        """Items with due_day <= day_key (default today): due_day asc, lapses desc, id asc.
        `limit` floors at 1 and is capped at 500."""
        day_key = day_key or _today()
        stmt = (
            select(ReviewItem)
            .options(selectinload(ReviewItem.question))
            .where(ReviewItem.due_day <= day_key)
            .order_by(ReviewItem.due_day, ReviewItem.lapses.desc(), ReviewItem.id)
            .limit(max(1, min(limit, MAX_DUE_LIMIT)))
        )
        return [schemas.ReviewItemOut.model_validate(r) for r in self.session.scalars(stmt)]

    def due_count(self, day_key: DayKey | None = None) -> int:
        day_key = day_key or _today()
        return self._count(ReviewItem.due_day <= day_key)

    def queue_summary(self) -> schemas.ReviewQueueSummary:
        today = _today()
        return schemas.ReviewQueueSummary(
            due_today=self._count(ReviewItem.due_day <= today),
            due_tomorrow=self._count(ReviewItem.due_day == shift_day(today, 1)),
            total_items=self._count(),
            reviewed_today=self._count(ReviewItem.last_reviewed_day == today),
        )

    def review(self, item_id: int, data: schemas.ReviewRequest) -> schemas.ReviewItemOut:
        """SM-2 update. Early review is allowed. Publishes ReviewItemReviewed after commit."""
        item = self._get_item(item_id)
        today = _today()
        q = _QUALITY[data.result]
        if q < 3:
            # Standard SM-2: a lapse leaves the ease factor unchanged.
            item.reps = 0
            item.interval_days = 1
            item.lapses += 1
        else:
            item.ease = round(max(MIN_EASE, item.ease + 0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)), 2)
            item.reps += 1
            if item.reps == 1:
                item.interval_days = 1
            elif item.reps == 2:
                item.interval_days = 6
            else:
                item.interval_days = max(1, round(item.interval_days * item.ease))
        item.due_day = shift_day(today, item.interval_days)
        item.last_result = data.result
        item.last_reviewed_day = today
        item.updated_at = now_utc()
        self.session.add(
            ReviewLog(
                review_item_id=item.id,
                question_id=item.question_id,
                result=data.result,
                time_minutes=data.time_minutes,
                note=data.note,
                ease_after=item.ease,
                interval_after=item.interval_days,
                day_key=today,
                created_at=now_utc(),
            )
        )
        self.session.commit()
        out = schemas.ReviewItemOut.model_validate(item)
        bus.publish(
            ReviewItemReviewed(
                review_item_id=item.id,
                question_id=item.question_id,
                result=data.result,
                next_due_day=item.due_day,
                day_key=today,
            )
        )
        return out

    def enqueue(self, question_id: int) -> schemas.ReviewItemOut:
        """Manual add for any outcome. Idempotent: an existing item is returned unchanged."""
        return self.enqueue_with_flag(question_id)[0]

    def enqueue_with_flag(self, question_id: int) -> tuple[schemas.ReviewItemOut, bool]:
        """Like `enqueue` but also says whether the item was newly created."""
        question = self._get(question_id)
        created = question.review_item is None
        if created:
            self._create_item(question)
            self.session.commit()
        assert question.review_item is not None
        return schemas.ReviewItemOut.model_validate(question.review_item), created

    def dequeue(self, item_id: int) -> None:
        """Delete the item ("I know this now") and clear Question.review_item_id."""
        item = self._get_item(item_id)
        item.question.review_item_id = None
        self.session.delete(item)
        self.session.commit()

    # --- internals -----------------------------------------------------------------
    def _get(self, question_id: int) -> Question:
        row = self.session.get(Question, question_id)
        if row is None:
            raise QuestionNotFoundError(question_id)
        return row

    def _get_item(self, item_id: int) -> ReviewItem:
        item = self.session.get(ReviewItem, item_id)
        if item is None:
            raise ReviewItemNotFoundError(item_id)
        return item

    def _count(self, *criteria: Any) -> int:
        stmt = select(func.count()).select_from(ReviewItem).where(*criteria)
        return int(self.session.scalar(stmt) or 0)

    def _create_item(self, question: Question) -> ReviewItem:
        """Attach a fresh item (due the day after the question's day) and sync review_item_id.
        Does not commit."""
        item = ReviewItem(
            ease=START_EASE,
            interval_days=1,
            due_day=shift_day(question.day_key, 1),
            reps=0,
            lapses=0,
        )
        question.review_item = item
        self.session.flush()
        question.review_item_id = item.id
        return item

    @staticmethod
    def _payload(data: schemas.QuestionCreate, logged_at: datetime) -> dict[str, Any]:
        """Column values for create and PUT: topics normalised, empty optionals -> None,
        day_key derived from logged_at."""
        return {
            "kind": data.kind,
            "source": data.source,
            "title": data.title or None,
            "topics": normalise_topics(data.topics),
            "difficulty": data.difficulty,
            "outcome": data.outcome,
            "time_minutes": data.time_minutes,
            "language": data.language or None,
            "insight": data.insight or None,
            "url": data.url or None,
            "logged_at": logged_at,
            "day_key": day_key_for(logged_at),
        }


class _Agg:
    """Running aggregate for one (topic|week, kind) group."""

    __slots__ = ("attempts", "last_day", "minutes_n", "minutes_sum", "solved")

    def __init__(self) -> None:
        self.attempts = 0
        self.solved = 0
        self.minutes_sum = 0.0
        self.minutes_n = 0
        self.last_day: DayKey | None = None

    def add(self, outcome: QuestionOutcome, minutes: float | None, day_key: DayKey) -> None:
        self.attempts += 1
        if outcome == QuestionOutcome.SOLVED:
            self.solved += 1
        if minutes is not None:
            self.minutes_sum += minutes
            self.minutes_n += 1
        if self.last_day is None or day_key > self.last_day:
            self.last_day = day_key

    @property
    def accuracy(self) -> float:
        return self.solved / self.attempts if self.attempts else 0.0

    @property
    def avg_minutes(self) -> float | None:
        return self.minutes_sum / self.minutes_n if self.minutes_n else None


def _rank_topics(topic_lists: Iterable[list[str]]) -> list[str]:
    """Distinct topics ordered by frequency (desc), then recency (input must be newest first),
    then alphabetically."""
    counts: Counter[str] = Counter()
    first_seen: dict[str, int] = {}
    for position, topics in enumerate(topic_lists):
        for topic in topics:
            counts[topic] += 1
            first_seen.setdefault(topic, position)
    return sorted(counts, key=lambda t: (-counts[t], first_seen[t], t))
