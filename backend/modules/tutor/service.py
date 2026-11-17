"""Tutor service. Rules are documented in README.md.

`now_utc` is imported by name so tests can monkeypatch `backend.modules.tutor.service.now_utc`.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.clock import (
    DayKey,
    day_key_for,
    ensure_utc,
    now_utc,
    parse_day_key,
    shift_day,
    tz,
)
from backend.core.domain_events import TutorSessionEnded, TutorSessionStarted
from backend.core.events import bus
from backend.core.types import QuestionKind, QuestionOutcome
from backend.modules.practice.schemas import QuestionCreate
from backend.modules.practice.service import PracticeService
from backend.modules.tutor import schemas
from backend.modules.tutor.enums import (
    MASTERY_LABELS,
    TutorArea,
    TutorErrorTag,
    TutorResult,
    TutorSessionMode,
)
from backend.modules.tutor.models import (
    TutorAttempt,
    TutorHabitNote,
    TutorMastery,
    TutorSession,
    TutorTopic,
)

SOURCE = "Claude tutor"
SCORE_WEIGHTS = {
    TutorResult.CORRECT: 1.0,
    TutorResult.CORRECT_TOO_SLOW: 0.75,
    TutorResult.RIGHT_IDEA_FLAWED: 0.5,
    TutorResult.WRONG: 0.0,
}
_AREA_ORDER = {a: i for i, a in enumerate(TutorArea)}
_KIND = {
    TutorArea.PROB: QuestionKind.PROBABILITY,
    TutorArea.STATS: QuestionKind.PROBABILITY,
    TutorArea.FIN: QuestionKind.BRAINTEASER,
    TutorArea.CODE: QuestionKind.LEETCODE,
}
_OUTCOME = {
    TutorResult.CORRECT: QuestionOutcome.SOLVED,
    TutorResult.CORRECT_TOO_SLOW: QuestionOutcome.SOLVED,
    TutorResult.RIGHT_IDEA_FLAWED: QuestionOutcome.HINT,
    TutorResult.WRONG: QuestionOutcome.FAILED,
}


class TopicNotFoundError(LookupError):
    pass


class SessionNotFoundError(LookupError):
    pass


class AttemptNotFoundError(LookupError):
    pass


NO_OPEN_SESSION = "no tutor session is open; call start_session first"


class SessionStateError(Exception):
    pass


class TopicExistsError(ValueError):
    pass


def _today() -> DayKey:
    return day_key_for(now_utc())


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def review_interval(
    result: TutorResult,
    hint_rung: int,
    time_seconds: int | None,
    target_seconds: int,
    parent_interval: int | None,
) -> int:
    """Days until the attempt is due again. First matching rule wins (see README)."""
    if result == TutorResult.WRONG or hint_rung == 4:
        return 0
    if result == TutorResult.RIGHT_IDEA_FLAWED or hint_rung in (2, 3):
        return 2
    if result == TutorResult.CORRECT and hint_rung == 0:
        on_target = time_seconds is not None and time_seconds <= target_seconds
        if on_target and parent_interval is not None:
            return 30 if parent_interval >= 14 else 14
        return 5
    return 3


def _local(dt: datetime) -> datetime:
    return ensure_utc(dt).astimezone(tz())


def _session_out(row: TutorSession) -> schemas.SessionOut:
    return schemas.SessionOut(
        id=row.id,
        mode=row.mode,
        goal=row.goal,
        started_at=_local(row.started_at),
        ended_at=_local(row.ended_at) if row.ended_at else None,
        day_key=row.day_key,
        gains=row.gains,
        habits_observed=row.habits_observed,
        next_session_plan=list(row.next_session_plan or []),
        summary=schemas.SessionSummary.model_validate(row.summary) if row.summary else None,
        imported=row.imported,
        plan_block_id=row.plan_block_id,
    )


def _attempt_out(row: TutorAttempt) -> schemas.AttemptOut:
    return schemas.AttemptOut(
        id=row.id,
        session_id=row.session_id,
        topic_id=row.topic_id,
        area=row.area,
        topic=row.topic.name,
        item=row.item,
        is_variant_of=row.is_variant_of,
        result=row.result,
        hint_rung=row.hint_rung,
        time_seconds=row.time_seconds,
        target_seconds=row.target_seconds,
        error_tags=[TutorErrorTag(t) for t in row.error_tags],
        notes=row.notes,
        attempted_at=_local(row.attempted_at),
        day_key=row.day_key,
        interval_days=row.interval_days,
        next_due=row.next_due,
        superseded_by=row.superseded_by,
        question_id=row.question_id,
    )


class TutorService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- topics ---------------------------------------------------------------------
    def _topic_rows(self, area: TutorArea | None, include_inactive: bool) -> list[TutorTopic]:
        stmt = select(TutorTopic)
        if area is not None:
            stmt = stmt.where(TutorTopic.area == area)
        if not include_inactive:
            stmt = stmt.where(TutorTopic.active.is_(True))
        rows = list(self.session.scalars(stmt))
        rows.sort(key=lambda t: (_AREA_ORDER[t.area], t.sort_order, t.name.lower(), t.id))
        return rows

    def list_topics(
        self, area: TutorArea | None = None, include_inactive: bool = False
    ) -> list[schemas.TopicOut]:
        return [
            schemas.TopicOut.model_validate(t) for t in self._topic_rows(area, include_inactive)
        ]

    def add_topic(self, area: TutorArea, name: str) -> schemas.TopicOut:
        name = name.strip()
        slug = slugify(name)
        if not slug:
            raise ValueError("topic name must contain a letter or digit")
        if self.session.scalar(
            select(TutorTopic.id).where(TutorTopic.area == area, TutorTopic.slug == slug)
        ):
            raise TopicExistsError(f"topic {name!r} already exists in {area.value}")
        top = self.session.scalar(
            select(func.max(TutorTopic.sort_order)).where(TutorTopic.area == area)
        )
        row = TutorTopic(
            area=area, name=name, slug=slug, sort_order=(top + 1) if top is not None else 0
        )
        self.session.add(row)
        self.session.commit()
        return schemas.TopicOut.model_validate(row)

    def update_topic(
        self,
        topic_id: int,
        name: str | None = None,
        active: bool | None = None,
        sort_order: int | None = None,
    ) -> schemas.TopicOut:
        row = self.session.get(TutorTopic, topic_id)
        if row is None:
            raise TopicNotFoundError(f"topic {topic_id} not found")
        if name is not None:
            slug = slugify(name)
            if not slug:
                raise ValueError("topic name must contain a letter or digit")
            clash = self.session.scalar(
                select(TutorTopic.id).where(
                    TutorTopic.area == row.area, TutorTopic.slug == slug, TutorTopic.id != row.id
                )
            )
            if clash:
                raise TopicExistsError(f"topic {name!r} already exists in {row.area.value}")
            row.name, row.slug = name.strip(), slug
        if active is not None:
            row.active = active
        if sort_order is not None:
            row.sort_order = sort_order
        self.session.commit()
        return schemas.TopicOut.model_validate(row)

    def resolve_topic(self, area: TutorArea, name_or_slug: str) -> TutorTopic:
        key = name_or_slug.strip().lower()
        slug = slugify(key)
        rows = [t for t in self._topic_rows(area, True)]
        for want_active in (True, False):
            for t in rows:
                if t.active is want_active and (
                    t.name.lower() == key or t.slug == key or (slug and t.slug == slug)
                ):
                    return t
        names = ", ".join(t.name for t in rows if t.active) or "(none)"
        raise TopicNotFoundError(
            f"unknown {area.value} topic {name_or_slug!r}; active topics: {names}"
        )

    # --- sessions -------------------------------------------------------------------
    def _get_session(self, session_id: int) -> TutorSession:
        row = self.session.get(TutorSession, session_id)
        if row is None:
            raise SessionNotFoundError(f"session {session_id} not found")
        return row

    def _open_row(self) -> TutorSession | None:
        return self.session.scalars(
            select(TutorSession)
            .where(TutorSession.ended_at.is_(None))
            .order_by(TutorSession.started_at.desc(), TutorSession.id.desc())
        ).first()

    def _require_open(self) -> TutorSession:
        row = self._open_row()
        if row is None:
            raise SessionStateError(NO_OPEN_SESSION)
        return row

    def current_session(self) -> schemas.SessionOut:
        """The one open session (404 at the API when there is none)."""
        row = self._open_row()
        if row is None:
            raise SessionNotFoundError(NO_OPEN_SESSION)
        return _session_out(row)

    def start_session(
        self, mode: TutorSessionMode, goal: str, plan_block_id: int | None = None
    ) -> schemas.SessionOut:
        """Opens a session; publishes TutorSessionStarted (the planner marks `plan_block_id`
        active). The block id is opaque here: the caller checks it exists."""
        open_row = self._open_row()
        if open_row is not None:
            raise SessionStateError(
                f"session {open_row.id} ({open_row.goal}) is still open; end it first"
            )
        now = now_utc()
        row = TutorSession(
            mode=mode,
            goal=goal.strip(),
            started_at=now,
            day_key=day_key_for(now),
            next_session_plan=[],
            plan_block_id=plan_block_id,
        )
        self.session.add(row)
        self.session.commit()
        bus.publish(
            TutorSessionStarted(
                session_id=row.id, day_key=row.day_key, plan_block_id=row.plan_block_id
            )
        )
        return _session_out(row)

    def get_session(self, session_id: int) -> schemas.SessionOut:
        return _session_out(self._get_session(session_id))

    def recent_sessions(self, n: int = 5) -> list[schemas.SessionOut]:
        stmt = (
            select(TutorSession)
            .order_by(TutorSession.started_at.desc(), TutorSession.id.desc())
            .limit(max(1, n))
        )
        return [_session_out(r) for r in self.session.scalars(stmt)]

    def end_session(
        self,
        session_id: int | None,
        gains: str | None = None,
        habits_observed: str | None = None,
        next_session_plan: list[str] | None = None,
        block_status: schemas.BlockStatusHint | None = None,
    ) -> schemas.SessionOut:
        """`session_id=None` ends the currently open session. `block_status` travels on the
        TutorSessionEnded event so the planner can close the linked block accordingly."""
        row = self._get_session(session_id) if session_id is not None else self._require_open()
        if row.ended_at is not None:
            raise SessionStateError(f"session {row.id} has already ended")
        ended_at = now_utc()
        self._finish(row, ended_at, gains, habits_observed, next_session_plan or [])
        self.session.commit()
        attempts = int((row.summary or {}).get("attempts", 0))
        ended_day = day_key_for(ensure_utc(row.ended_at or ended_at))  # the END day, not the start
        bus.publish(
            TutorSessionEnded(
                session_id=row.id,
                day_key=ended_day,
                attempts=attempts,
                plan_block_id=row.plan_block_id,
                block_status=block_status,
                ended_at=ensure_utc(row.ended_at or ended_at),
            )
        )
        return _session_out(row)

    def delete_session(self, session_id: int) -> None:
        """Removes a session that has **no attempts** (empty "planning only" sessions). A session
        with attempts is evidence and raises SessionStateError (409)."""
        row = self._get_session(session_id)
        n = self.session.scalar(
            select(func.count(TutorAttempt.id)).where(TutorAttempt.session_id == row.id)
        )
        if n:
            raise SessionStateError(
                f"session {row.id} has {n} attempt{'s' if n != 1 else ''} and cannot be deleted"
            )
        if row.ended_at is None and row.plan_block_id is not None:
            raise SessionStateError(
                f"session {row.id} is open and linked to planner block {row.plan_block_id}; "
                "end it first so the block is closed properly"
            )
        self.session.delete(row)
        self.session.commit()

    def sessions_for_blocks(self, block_ids: list[int]) -> dict[int, list[schemas.SessionOut]]:
        """Sessions started for planner blocks, keyed by block id, oldest first. Blocks without
        sessions are absent from the result."""
        if not block_ids:
            return {}
        stmt = (
            select(TutorSession)
            .where(TutorSession.plan_block_id.in_(block_ids))
            .order_by(TutorSession.started_at, TutorSession.id)
        )
        out: dict[int, list[schemas.SessionOut]] = {}
        for row in self.session.scalars(stmt):
            if row.plan_block_id is not None:
                out.setdefault(row.plan_block_id, []).append(_session_out(row))
        return out

    def _finish(
        self,
        row: TutorSession,
        ended_at: datetime,
        gains: str | None,
        habits_observed: str | None,
        plan: list[str],
    ) -> None:
        row.ended_at = ended_at
        row.gains = gains
        row.habits_observed = habits_observed
        row.next_session_plan = list(plan)
        row.summary = self._summary(row).model_dump(mode="json")

    def _summary(self, row: TutorSession) -> schemas.SessionSummary:
        attempts = list(
            self.session.scalars(
                select(TutorAttempt)
                .where(TutorAttempt.session_id == row.id)
                .order_by(TutorAttempt.id)
            )
        )
        by_result = {r: 0 for r in TutorResult}
        tags = {t: 0 for t in TutorErrorTag}
        topics: dict[tuple[TutorArea, str], int] = {}
        for a in attempts:
            by_result[a.result] += 1
            for t in a.error_tags:
                tags[TutorErrorTag(t)] += 1
            key = (a.area, a.topic.name)
            topics[key] = topics.get(key, 0) + 1
        n = len(attempts)
        timed = [a for a in attempts if a.time_seconds is not None]
        on_target = sum(1 for a in timed if (a.time_seconds or 0) <= a.target_seconds)
        ended = row.ended_at or now_utc()
        minutes = (ensure_utc(ended) - ensure_utc(row.started_at)).total_seconds() / 60
        return schemas.SessionSummary(
            attempts=n,
            by_result=by_result,
            score=round(sum(SCORE_WEIGHTS[a.result] for a in attempts) / n, 2) if n else None,
            avg_hint_rung=round(sum(a.hint_rung for a in attempts) / n, 2) if n else None,
            pct_on_target=round(100 * on_target / len(timed)) if timed else None,
            error_tag_counts=tags,
            topics=[
                schemas.SessionTopicCount(area=k[0], topic=k[1], attempts=v)
                for k, v in topics.items()
            ],
            duration_minutes=round(max(0.0, minutes), 1),
        )

    # --- attempts -------------------------------------------------------------------
    def log_attempt(self, data: schemas.AttemptCreate) -> schemas.AttemptOut:
        """`data.session_id=None` logs into the currently open session."""
        if data.session_id is None:
            sess = self._require_open()
        else:
            sess = self._get_session(data.session_id)
        if sess.ended_at is not None:
            raise SessionStateError(f"session {sess.id} has already ended")
        return self._log(sess, data, now_utc())

    def _check_variant(self, variant_of: int | None) -> TutorAttempt | None:
        if variant_of is None:
            return None
        parent = self.session.get(TutorAttempt, variant_of)
        if parent is None:
            raise AttemptNotFoundError(f"attempt {variant_of} not found")
        return parent

    def _log(
        self, sess: TutorSession, data: schemas.AttemptBase, attempted_at: datetime
    ) -> schemas.AttemptOut:
        parent = self._check_variant(data.is_variant_of)
        topic = self.resolve_topic(data.area, data.topic)
        day = day_key_for(attempted_at)
        interval = review_interval(
            data.result,
            data.hint_rung,
            data.time_seconds,
            data.target_seconds,
            parent.interval_days if parent else None,
        )
        item = data.item.strip()
        row = TutorAttempt(
            session_id=sess.id,
            topic_id=topic.id,
            area=data.area,
            item=item,
            is_variant_of=data.is_variant_of,
            result=data.result,
            hint_rung=data.hint_rung,
            time_seconds=data.time_seconds,
            target_seconds=data.target_seconds,
            error_tags=[str(t.value) for t in data.error_tags],
            notes=data.notes,
            attempted_at=attempted_at,
            day_key=day,
            interval_days=interval,
            next_due=shift_day(day, interval),
        )
        self.session.add(row)
        self.session.flush()

        # supersede the parent and earlier same-item attempts in this topic
        touched = {topic.id}
        if parent is not None:
            parent.superseded_by = row.id
            touched.add(parent.topic_id)
        same = self.session.scalars(
            select(TutorAttempt).where(
                TutorAttempt.topic_id == topic.id,
                TutorAttempt.superseded_by.is_(None),
                TutorAttempt.id != row.id,
            )
        )
        for other in same:
            if other.item.strip().lower() == item.lower():
                other.superseded_by = row.id
        self.session.flush()

        mastery = self._mastery_row(topic.id)
        if mastery.level == 0:
            mastery.level = 1
        mastery.last_seen = day
        mastery.updated_at = now_utc()
        for topic_id in touched:
            self._refresh_next_due(topic_id)

        # One commit (inside log_question) covers attempt, supersede, mastery and the question.
        minutes = round(data.time_seconds / 60, 1) if data.time_seconds else None
        question = PracticeService(self.session).log_question(
            QuestionCreate(
                kind=_KIND[data.area],
                source=SOURCE,
                title=item[:200],
                topics=[data.area.value.lower(), topic.slug],
                difficulty=3,
                outcome=_OUTCOME[data.result],
                time_minutes=minutes,
                insight=data.notes[:2000] if data.notes else None,
                logged_at=attempted_at,
                auto_enqueue=False,
            )
        )
        row.question_id = question.id
        self.session.commit()
        return _attempt_out(row)

    def _mastery_row(self, topic_id: int) -> TutorMastery:
        row = self.session.scalar(select(TutorMastery).where(TutorMastery.topic_id == topic_id))
        if row is None:
            row = TutorMastery(topic_id=topic_id, level=0)
            self.session.add(row)
            self.session.flush()
        return row

    def _refresh_next_due(self, topic_id: int) -> None:
        due = self.session.scalar(
            select(func.min(TutorAttempt.next_due)).where(
                TutorAttempt.topic_id == topic_id, TutorAttempt.superseded_by.is_(None)
            )
        )
        self._mastery_row(topic_id).next_due = due

    def due_items(self, as_of: DayKey | None = None) -> list[schemas.DueItemOut]:
        as_of = as_of or _today()
        stmt = (
            select(TutorAttempt)
            .where(TutorAttempt.superseded_by.is_(None), TutorAttempt.next_due <= as_of)
            .order_by(TutorAttempt.next_due, TutorAttempt.attempted_at, TutorAttempt.id)
        )
        today = parse_day_key(as_of)
        return [
            schemas.DueItemOut(
                attempt_id=a.id,
                session_id=a.session_id,
                area=a.area,
                topic=a.topic.name,
                item=a.item,
                result=a.result,
                hint_rung=a.hint_rung,
                error_tags=[TutorErrorTag(t) for t in a.error_tags],
                notes=a.notes,
                next_due=a.next_due,
                days_overdue=(today - parse_day_key(a.next_due)).days,
                is_variant_of=a.is_variant_of,
                interval_days=a.interval_days,
            )
            for a in self.session.scalars(stmt)
        ]

    def attempts_by_ids(self, attempt_ids: list[int]) -> list[schemas.AttemptOut]:
        """The attempts with these ids (missing ids are simply absent), in id order. The planner
        uses this to validate links and to tell whether a scheduled item was re-logged
        (`superseded_by` + the superseder's `session_id`)."""
        ids = sorted({int(i) for i in attempt_ids})
        if not ids:
            return []
        stmt = select(TutorAttempt).where(TutorAttempt.id.in_(ids)).order_by(TutorAttempt.id)
        return [_attempt_out(a) for a in self.session.scalars(stmt)]

    def resolve_topic_slug(self, ref: str, area: TutorArea | None = None) -> schemas.TopicOut:
        """A topic by slug (or name) across areas: `"hashing"`, `"Code:hashing"`, `"Code/hashing"`.
        A bare slug that exists in several areas needs the area prefix (or `area`), otherwise
        ValueError; an unknown slug raises TopicNotFoundError."""
        text = ref.strip()
        want_area = area
        if ":" in text or "/" in text:
            prefix, _, rest = text.replace("/", ":").partition(":")
            want_area = schemas.TopicCreate(area=prefix.strip(), name="x").area
            text = rest.strip()
        key = text.lower()
        slug = slugify(key)
        rows = [
            t
            for t in self._topic_rows(want_area, True)
            if t.slug == key or t.slug == slug or t.name.lower() == key
        ]
        active = [t for t in rows if t.active]
        rows = active or rows
        if not rows:
            raise TopicNotFoundError(f"unknown topic slug {ref!r} (see list_topics)")
        if len({t.area for t in rows}) > 1:
            areas = ", ".join(f"{t.area.value}:{t.slug}" for t in rows)
            raise ValueError(f"topic slug {ref!r} exists in several areas; use one of: {areas}")
        return schemas.TopicOut.model_validate(rows[0])

    # --- mastery --------------------------------------------------------------------
    def _mastery_out(
        self, topic: TutorTopic, m: TutorMastery | None, attempts: int = 0
    ) -> schemas.MasteryOut:
        level = m.level if m else 0
        return schemas.MasteryOut(
            area=topic.area,
            topic=topic.name,
            slug=topic.slug,
            level=level,
            label=MASTERY_LABELS[level],
            last_seen=m.last_seen if m else None,
            next_due=m.next_due if m else None,
            notes=m.notes if m else None,
            attempts=attempts,
        )

    def _attempt_counts(self) -> dict[int, int]:
        rows = self.session.execute(
            select(TutorAttempt.topic_id, func.count(TutorAttempt.id)).group_by(
                TutorAttempt.topic_id
            )
        )
        return {int(topic_id): int(n) for topic_id, n in rows}

    def mastery(self) -> list[schemas.MasteryOut]:
        """One row per active topic, with the attempt count the profile's stats radar uses."""
        rows = {m.topic_id: m for m in self.session.scalars(select(TutorMastery))}
        counts = self._attempt_counts()
        return [
            self._mastery_out(t, rows.get(t.id), counts.get(t.id, 0))
            for t in self._topic_rows(None, False)
        ]

    def update_mastery(
        self, area: TutorArea, topic: str, level: int, notes: str | None = None
    ) -> schemas.MasteryOut:
        if level not in MASTERY_LABELS:
            raise ValueError("level must be between 0 and 4")
        t = self.resolve_topic(area, topic)
        m = self._mastery_row(t.id)
        m.level = level
        if notes is not None:
            m.notes = notes
        m.updated_at = now_utc()
        self.session.commit()
        return self._mastery_out(t, m, self._attempt_counts().get(t.id, 0))

    # --- error tags -----------------------------------------------------------------
    def error_tag_counts(
        self, since: DayKey | None = None, last_n_sessions: int | None = None
    ) -> schemas.ErrorTagCounts:
        stmt = select(TutorAttempt)
        session_ids: list[int] | None = None
        if last_n_sessions is not None:
            session_ids = list(
                self.session.scalars(
                    select(TutorSession.id)
                    .order_by(TutorSession.started_at.desc(), TutorSession.id.desc())
                    .limit(max(0, last_n_sessions))
                )
            )
            stmt = stmt.where(TutorAttempt.session_id.in_(session_ids))
        if since is not None:
            stmt = stmt.where(TutorAttempt.day_key >= since)
        attempts = list(self.session.scalars(stmt))
        counts = Counter(t for a in attempts for t in a.error_tags)
        sessions = {a.session_id for a in attempts}
        if session_ids is not None and since is None:
            sessions_considered = len(session_ids)
        else:
            sessions_considered = len(sessions)
        return schemas.ErrorTagCounts(
            counts={t: counts.get(t.value, 0) for t in TutorErrorTag},
            attempts_considered=len(attempts),
            sessions_considered=sessions_considered,
        )

    # --- habit notes ----------------------------------------------------------------
    def add_habit_note(self, text: str) -> schemas.HabitNoteOut:
        text = text.strip()
        if not text:
            raise ValueError("text must not be empty")
        row = TutorHabitNote(text=text, created_at=now_utc())
        self.session.add(row)
        self.session.commit()
        return schemas.HabitNoteOut(id=row.id, text=row.text, created_at=_local(row.created_at))

    def habit_notes(self) -> list[schemas.HabitNoteOut]:
        stmt = select(TutorHabitNote).order_by(TutorHabitNote.created_at, TutorHabitNote.id)
        return [
            schemas.HabitNoteOut(id=r.id, text=r.text, created_at=_local(r.created_at))
            for r in self.session.scalars(stmt)
        ]

    # --- import ---------------------------------------------------------------------
    def import_session(self, data: schemas.SessionImport) -> schemas.SessionOut:
        """Historical import: never touches an open session, never blocked by one."""
        now = now_utc()
        started = ensure_utc(data.started_at) if data.started_at else now
        ended = ensure_utc(data.ended_at) if data.ended_at else now
        for a in data.attempts:  # fail before writing anything
            self.resolve_topic(a.area, a.topic)
            self._check_variant(a.is_variant_of)
        row = TutorSession(
            mode=data.mode,
            goal=data.goal.strip(),
            started_at=started,
            day_key=day_key_for(started),
            next_session_plan=[],
            imported=True,
        )
        self.session.add(row)
        self.session.commit()
        for i, a in enumerate(data.attempts):
            at = ensure_utc(a.attempted_at) if a.attempted_at else started + timedelta(minutes=i)
            self._log(row, a, at)
        self._finish(row, ended, data.gains, data.habits_observed, data.next_session_plan)
        self.session.commit()
        return _session_out(row)


def seed(session: Session, data: dict[str, Any]) -> int:
    svc = TutorService(session)
    inserted = 0
    for entry in data.get("topics", []):
        area = schemas.TopicCreate.model_validate(entry)
        try:
            svc.add_topic(area.area, area.name)
        except TopicExistsError:
            continue
        inserted += 1
    return inserted
