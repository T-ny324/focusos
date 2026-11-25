"""Tutor service. Rules are documented in README.md.

`now_utc` is imported by name so tests can monkeypatch `backend.modules.tutor.service.now_utc`.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.core.clock import (
    DayKey,
    day_key_for,
    ensure_utc,
    now_utc,
    parse_day_key,
    shift_day,
    today_key,
    tz,
)
from backend.core.domain_events import TutorSessionEnded, TutorSessionStarted
from backend.core.events import bus
from backend.core.types import QuestionKind, QuestionOutcome
from backend.modules.practice.schemas import QuestionCreate
from backend.modules.practice.service import PracticeService
from backend.modules.tracks.service import TrackNotFoundError as PriorityTrackNotFoundError
from backend.modules.tracks.service import TracksService
from backend.modules.tutor import legacy, progress, schemas
from backend.modules.tutor.enums import (
    MASTERY_LABELS,
    TrackStatus,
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
    TutorTrack,
)

SOURCE = "Claude tutor"
SCORE_WEIGHTS = {
    TutorResult.CORRECT: 1.0,
    TutorResult.CORRECT_TOO_SLOW: 0.75,
    TutorResult.RIGHT_IDEA_FLAWED: 0.5,
    TutorResult.WRONG: 0.0,
}
MIRROR_KINDS: dict[str, QuestionKind] = {
    "probability": QuestionKind.PROBABILITY,
    "brainteasers": QuestionKind.BRAINTEASER,
    "leetcode": QuestionKind.LEETCODE,
}
"""Practice mirror: attempts on a track whose `plan_track_key` is one of these priority tracks are
also logged as practice questions of that kind; other tracks (ML, CUDA, agents, …) are not."""
_OUTCOME = {
    TutorResult.CORRECT: QuestionOutcome.SOLVED,
    TutorResult.CORRECT_TOO_SLOW: QuestionOutcome.SOLVED,
    TutorResult.RIGHT_IDEA_FLAWED: QuestionOutcome.HINT,
    TutorResult.WRONG: QuestionOutcome.FAILED,
}


class TopicNotFoundError(LookupError):
    pass


class TrackNotFoundError(LookupError):
    pass


class SessionNotFoundError(LookupError):
    pass


class AttemptNotFoundError(LookupError):
    pass


NO_OPEN_SESSION = "no tutor session is open; call start_session first"


class SessionStateError(Exception):
    pass


class TopicArchivedError(SessionStateError):
    """Logging on an archived topic or track (409); the message says how to restore it."""


class TopicExistsError(ValueError):
    pass


class TrackExistsError(ValueError):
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


def _in_scope(topic: TutorTopic) -> bool:
    """Active topic in an active track: what progress, due items and plans count."""
    return bool(topic.active) and topic.track.status == TrackStatus.ACTIVE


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
        track=row.topic.track.slug,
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


def _topic_out(t: TutorTopic) -> schemas.TopicOut:
    return schemas.TopicOut(
        id=t.id,
        track_id=t.track_id,
        track=t.track.slug,
        name=t.name,
        slug=t.slug,
        sort_order=t.sort_order,
        active=t.active,
        archived_at=_local(t.archived_at) if t.archived_at else None,
        archived=not _in_scope(t),
        created_at=_local(t.created_at),
    )


class TutorService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- tracks ---------------------------------------------------------------------
    def _track_rows(self, include_archived: bool = False) -> list[TutorTrack]:
        stmt = select(TutorTrack).options(selectinload(TutorTrack.topics))
        if not include_archived:
            stmt = stmt.where(TutorTrack.status == TrackStatus.ACTIVE)
        rows = list(self.session.scalars(stmt))
        rows.sort(key=lambda t: (t.status != TrackStatus.ACTIVE, t.sort_order, t.id))
        return rows

    def _track(self, ref: str | TutorTrack) -> TutorTrack:
        """A track by slug or name (case-insensitive), archived ones included. An exact slug wins
        over a slugified reference, which wins over a name match."""
        if isinstance(ref, TutorTrack):
            return ref
        key = ref.strip().lower()
        slug = slugify(key)
        rows = self._track_rows(include_archived=True)
        matchers: list[Callable[[TutorTrack], bool]] = [
            lambda t: t.slug == key,
            lambda t: bool(slug) and t.slug == slug,
            lambda t: t.name.lower() == key,
        ]
        for match in matchers:
            hit = next((t for t in rows if match(t)), None)
            if hit is not None:
                return hit
        active = ", ".join(t.slug for t in self._track_rows()) or "(none)"
        raise TrackNotFoundError(f"unknown track {ref!r}; active tracks: {active}")

    def _check_track_name(self, name: str, except_id: int | None = None) -> str:
        """A track name must not resolve to another track by name or by slug (lookups accept
        either), or `get_track` would pick the wrong one."""
        name = name.strip()
        slug = slugify(name)
        if not slug:
            raise ValueError("track name must contain a letter or digit")
        for other in self._track_rows(include_archived=True):
            if other.id == except_id:
                continue
            if slug == other.slug or name.lower() in (other.name.lower(), other.slug):
                raise TrackExistsError(
                    f"track name {name!r} clashes with track {other.slug!r} ({other.name})"
                )
        return slug

    def _track_out(self, row: TutorTrack) -> schemas.TrackOut:
        active = sum(1 for t in row.topics if t.active)
        return schemas.TrackOut(
            id=row.id,
            name=row.name,
            slug=row.slug,
            description=row.description,
            colour=row.colour,
            icon=row.icon,
            status=row.status,
            weight=row.weight,
            target_level=row.target_level,
            sort_order=row.sort_order,
            plan_track_key=row.plan_track_key,
            created_at=_local(row.created_at),
            archived_at=_local(row.archived_at) if row.archived_at else None,
            topics_active=active,
            topics_archived=len(row.topics) - active,
        )

    def list_tracks(self, include_archived: bool = False) -> list[schemas.TrackOut]:
        return [self._track_out(t) for t in self._track_rows(include_archived)]

    def get_track(self, ref: str) -> schemas.TrackOut:
        return self._track_out(self._track(ref))

    def _check_plan_track(self, key: str | None) -> str | None:
        key = (key or "").strip() or None
        if key is None:
            return None
        try:
            TracksService(self.session).get_track(key)
        except PriorityTrackNotFoundError as exc:
            keys = ", ".join(
                t.key for t in TracksService(self.session).list_tracks(include_inactive=True)
            )
            raise ValueError(f"unknown plan_track_key {key!r}; tracks: {keys}") from exc
        return key

    def add_track(self, data: schemas.TrackCreate) -> schemas.TrackOut:
        name = data.name.strip()
        slug = self._check_track_name(name)
        top = self.session.scalar(select(func.max(TutorTrack.sort_order)))
        row = TutorTrack(
            name=name,
            slug=slug,
            description=(data.description or "").strip() or None,
            colour=(data.colour or "").strip() or None,
            icon=(data.icon or "").strip() or None,
            status=TrackStatus.ACTIVE,
            weight=data.weight,
            target_level=data.target_level,
            sort_order=(
                data.sort_order
                if data.sort_order is not None
                else (top + 1 if top is not None else 0)
            ),
            plan_track_key=self._check_plan_track(data.plan_track_key),
            created_at=now_utc(),
        )
        self.session.add(row)
        self.session.commit()
        return self._track_out(row)

    def update_track(self, ref: str, data: schemas.TrackUpdate) -> schemas.TrackOut:
        """Changes only the fields sent; the slug never changes (stat sources and plans use it)."""
        row = self._track(ref)
        sent = data.model_fields_set
        if "name" in sent and data.name is not None:
            self._check_track_name(data.name, except_id=row.id)
            row.name = data.name.strip()
        if "description" in sent:
            row.description = (data.description or "").strip() or None
        if "colour" in sent:
            row.colour = (data.colour or "").strip() or None
        if "icon" in sent:
            row.icon = (data.icon or "").strip() or None
        if "weight" in sent and data.weight is not None:
            row.weight = data.weight
        if "target_level" in sent and data.target_level is not None:
            row.target_level = data.target_level
        if "plan_track_key" in sent:
            row.plan_track_key = self._check_plan_track(data.plan_track_key)
        if "sort_order" in sent and data.sort_order is not None:
            row.sort_order = data.sort_order
        self.session.commit()
        return self._track_out(row)

    def archive_track(self, ref: str) -> schemas.TrackOut:
        """Idempotent. Topics, mastery, attempts and snapshots are untouched."""
        row = self._track(ref)
        if row.status != TrackStatus.ARCHIVED:
            row.status = TrackStatus.ARCHIVED
            row.archived_at = now_utc()
            self.session.commit()
        return self._track_out(row)

    def restore_track(self, ref: str) -> schemas.TrackOut:
        row = self._track(ref)
        if row.status != TrackStatus.ACTIVE:
            row.status = TrackStatus.ACTIVE
            row.archived_at = None
            self.session.commit()
        return self._track_out(row)

    # --- topics ---------------------------------------------------------------------
    def _topic_rows(
        self, track: TutorTrack | None = None, include_archived: bool = False
    ) -> list[TutorTopic]:
        stmt = select(TutorTopic).options(selectinload(TutorTopic.track))
        if track is not None:
            stmt = stmt.where(TutorTopic.track_id == track.id)
        rows = list(self.session.scalars(stmt))
        if not include_archived:
            rows = [t for t in rows if _in_scope(t)]
        rows.sort(
            key=lambda t: (
                t.track.status != TrackStatus.ACTIVE,
                t.track.sort_order,
                t.track.id,
                t.sort_order,
                t.name.lower(),
                t.id,
            )
        )
        return rows

    def list_topics(
        self, track: str | None = None, include_archived: bool = False
    ) -> list[schemas.TopicOut]:
        track_row = self._track(track) if track else None
        return [_topic_out(t) for t in self._topic_rows(track_row, include_archived)]

    def _next_sort_order(self, track: TutorTrack) -> int:
        top = self.session.scalar(
            select(func.max(TutorTopic.sort_order)).where(TutorTopic.track_id == track.id)
        )
        return (top + 1) if top is not None else 0

    def _slug_clash(self, track: TutorTrack, slug: str, except_id: int | None = None) -> bool:
        stmt = select(TutorTopic.id).where(TutorTopic.track_id == track.id, TutorTopic.slug == slug)
        if except_id is not None:
            stmt = stmt.where(TutorTopic.id != except_id)
        return self.session.scalar(stmt) is not None

    def add_topic(self, track: str, name: str) -> schemas.TopicOut:
        track_row = self._track(track)
        name = name.strip()
        slug = slugify(name)
        if not slug:
            raise ValueError("topic name must contain a letter or digit")
        if self._slug_clash(track_row, slug):
            raise TopicExistsError(f"topic {name!r} already exists in track {track_row.slug}")
        row = TutorTopic(
            track_id=track_row.id,
            name=name,
            slug=slug,
            sort_order=self._next_sort_order(track_row),
            created_at=now_utc(),
        )
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return _topic_out(row)

    def topic_by_ref(self, ref: str) -> TutorTopic:
        """A topic by numeric id, or by name / slug / `track:slug` (see `resolve_topic`)."""
        text = ref.strip()
        if text.isdigit():
            row = self.session.get(TutorTopic, int(text))
            if row is None:
                raise TopicNotFoundError(f"topic {text} not found")
            return row
        return self.resolve_topic(text)

    def update_topic(
        self,
        ref: str,
        name: str | None = None,
        active: bool | None = None,
        sort_order: int | None = None,
    ) -> schemas.TopicOut:
        row = self.topic_by_ref(ref)
        if name is not None:
            slug = slugify(name)
            if not slug:
                raise ValueError("topic name must contain a letter or digit")
            if self._slug_clash(row.track, slug, except_id=row.id):
                raise TopicExistsError(f"topic {name!r} already exists in track {row.track.slug}")
            row.name, row.slug = name.strip(), slug
        if active is not None:
            self._set_topic_active(row, active)
        if sort_order is not None:
            row.sort_order = sort_order
        self.session.commit()
        return _topic_out(row)

    def _set_topic_active(self, row: TutorTopic, active: bool) -> None:
        if active and not row.active:
            row.active = True
            row.archived_at = None
        elif not active and row.active:
            row.active = False
            row.archived_at = now_utc()

    def archive_topic(self, ref: str) -> schemas.TopicOut:
        row = self.topic_by_ref(ref)
        self._set_topic_active(row, False)
        self.session.commit()
        return _topic_out(row)

    def restore_topic(self, ref: str) -> schemas.TopicOut:
        """Refused while the topic's track is archived: restoring the topic alone would change
        nothing visible, so the message names the track to restore first."""
        row = self.topic_by_ref(ref)
        if row.track.status != TrackStatus.ACTIVE:
            raise TopicArchivedError(
                f"topic {row.name!r} is in the archived track {row.track.slug!r}; call "
                f"restore_track({row.track.slug!r}) first"
            )
        self._set_topic_active(row, True)
        self.session.commit()
        return _topic_out(row)

    def move_topic(self, ref: str, track: str) -> schemas.TopicOut:
        """Moves a topic (with its mastery and attempts) to another track; 409 on a slug clash."""
        row = self.topic_by_ref(ref)
        target = self._track(track)
        if target.id != row.track_id:
            if self._slug_clash(target, row.slug):
                raise TopicExistsError(f"topic {row.name!r} already exists in track {target.slug}")
            row.track_id = target.id
            row.track = target
            row.sort_order = self._next_sort_order(target)
            self.session.commit()
            self.session.refresh(row)
        return _topic_out(row)

    def resolve_topic(self, ref: str, track: str | TutorTrack | None = None) -> TutorTopic:
        """A topic by name or slug, across tracks: `"hashing"`, `"ml-frameworks-pytorch:cnn"`,
        `"ML frameworks (PyTorch)/CNN"`. Active topics in active tracks win over archived ones;
        a reference that still matches topics in several tracks raises ValueError naming them
        (`track:slug`); nothing matching raises TopicNotFoundError."""
        text = ref.strip()
        want: TutorTrack | None = self._track(track) if track is not None else None
        rows = self._matching_topics(text, want)
        scope = want  # the track an error message should point at
        if not rows:
            # "track:topic" / "track/topic" — but names may contain "/" ("Conditional/Bayes"),
            # so a prefix only counts when it names a track.
            for sep in (":", "/"):
                prefix, found, rest = text.partition(sep)
                if not found or not prefix.strip() or not rest.strip():
                    continue
                try:
                    prefixed = self._track(prefix.strip())
                except TrackNotFoundError:
                    continue
                scope = prefixed
                rows = self._matching_topics(rest.strip(), prefixed)
                if rows:
                    want = prefixed
                    break
        if not rows and want is None:
            legacy_hit = self._legacy_slug_match(text)
            if legacy_hit is not None:
                rows = [legacy_hit]
        if not rows:
            where = f" in track {scope.slug}" if scope is not None else ""
            names = ", ".join(t.name for t in self._topic_rows(scope)) or "(none)"
            raise TopicNotFoundError(f"unknown topic {ref!r}{where}; active topics: {names}")
        live = [t for t in rows if _in_scope(t)]
        chosen = live or rows
        if len({t.track_id for t in chosen}) > 1:
            options = ", ".join(f"{t.track.slug}:{t.slug}" for t in chosen)
            raise ValueError(f"topic {ref!r} exists in several tracks; use one of: {options}")
        return chosen[0]

    def _legacy_slug_match(self, text: str) -> TutorTopic | None:
        """Slugs from before the 2026-11-25 migration carried the group prefix
        (`ml-training-loop`, `scratch-pca-via-svd`, `c-templates`); the prefix now names the
        track and the rest is the topic's slug there. Used only when nothing else matched."""
        slug = slugify(text)
        by_slug = {t.slug: t for t in self._track_rows(include_archived=True)}
        for rule in legacy.LEGACY_TRACKS:
            if rule.prefix is None or rule.slug not in by_slug:
                continue
            head = slugify(rule.prefix) + "-"
            if slug.startswith(head):
                rest = slug[len(head) :]
                for topic in by_slug[rule.slug].topics:
                    if topic.slug == rest:
                        return topic
        return None

    def _matching_topics(self, text: str, track: TutorTrack | None) -> list[TutorTopic]:
        key = text.lower()
        slug = slugify(key)
        return [
            t
            for t in self._topic_rows(track, include_archived=True)
            if t.name.lower() == key or t.slug == key or (slug and t.slug == slug)
        ]

    def resolve_topic_slug(self, ref: str, track: str | None = None) -> schemas.TopicOut:
        """`resolve_topic` for other modules (the planner): the topic as `TopicOut`."""
        return _topic_out(self.resolve_topic(ref, track))

    def topics_by_ids(self, topic_ids: list[int]) -> list[schemas.TopicOut]:
        """The topics with these ids (missing ids absent), archived ones included."""
        ids = sorted({int(i) for i in topic_ids})
        if not ids:
            return []
        stmt = (
            select(TutorTopic)
            .options(selectinload(TutorTopic.track))
            .where(TutorTopic.id.in_(ids))
            .order_by(TutorTopic.id)
        )
        return [_topic_out(t) for t in self.session.scalars(stmt)]

    @staticmethod
    def _require_live(topic: TutorTopic) -> None:
        if topic.track.status != TrackStatus.ACTIVE:
            raise TopicArchivedError(
                f"track {topic.track.slug!r} ({topic.track.name}) is archived; call "
                f"restore_track({topic.track.slug!r}) before logging attempts on {topic.name!r}"
            )
        if not topic.active:
            raise TopicArchivedError(
                f"topic {topic.name!r} ({topic.track.slug}:{topic.slug}) is archived; call "
                f"restore_topic({topic.slug!r}) to log attempts on it again"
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
        topics: dict[tuple[str, str], int] = {}
        for a in attempts:
            by_result[a.result] += 1
            for t in a.error_tags:
                tags[TutorErrorTag(t)] += 1
            key = (a.topic.track.slug, a.topic.name)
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
                schemas.SessionTopicCount(track=k[0], topic=k[1], attempts=v)
                for k, v in topics.items()
            ],
            duration_minutes=round(max(0.0, minutes), 1),
        )

    # --- attempts -------------------------------------------------------------------
    def log_attempt(self, data: schemas.AttemptCreate) -> schemas.AttemptOut:
        """`data.session_id=None` logs into the currently open session. An archived topic or
        track is refused (TopicArchivedError, 409) with the restore call to make."""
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
        topic = self.resolve_topic(data.topic, data.track)
        self._require_live(topic)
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

        # Practice mirror for tracks filed under a practice priority track (see MIRROR_KINDS).
        # One commit (inside log_question) covers attempt, supersede, mastery and the question.
        kind = MIRROR_KINDS.get(topic.track.plan_track_key or "")
        if kind is not None:
            minutes = round(data.time_seconds / 60, 1) if data.time_seconds else None
            question = PracticeService(self.session).log_question(
                QuestionCreate(
                    kind=kind,
                    source=SOURCE,
                    title=item[:200],
                    topics=[topic.track.slug, topic.slug],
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

    def due_items(
        self, as_of: DayKey | None = None, include_archived: bool = False
    ) -> list[schemas.DueItemOut]:
        """Unsuperseded attempts due on or before `as_of`; by default only on active topics of
        active tracks (an archived track's reviews are parked with it)."""
        as_of = as_of or _today()
        stmt = (
            select(TutorAttempt)
            .join(TutorAttempt.topic)
            .join(TutorTopic.track)
            .where(TutorAttempt.superseded_by.is_(None), TutorAttempt.next_due <= as_of)
            .order_by(TutorAttempt.next_due, TutorAttempt.attempted_at, TutorAttempt.id)
        )
        if not include_archived:
            stmt = stmt.where(TutorTopic.active.is_(True), TutorTrack.status == TrackStatus.ACTIVE)
        today = parse_day_key(as_of)
        return [
            schemas.DueItemOut(
                attempt_id=a.id,
                session_id=a.session_id,
                track=a.topic.track.slug,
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

    # --- mastery --------------------------------------------------------------------
    def _mastery_out(
        self, topic: TutorTopic, m: TutorMastery | None, attempts: int = 0
    ) -> schemas.MasteryOut:
        level = m.level if m else 0
        return schemas.MasteryOut(
            topic_id=topic.id,
            track=topic.track.slug,
            topic=topic.name,
            slug=topic.slug,
            level=level,
            label=MASTERY_LABELS[level],
            last_seen=m.last_seen if m else None,
            next_due=m.next_due if m else None,
            notes=m.notes if m else None,
            attempts=attempts,
            archived=not _in_scope(topic),
        )

    def _attempt_counts(self) -> dict[int, int]:
        rows = self.session.execute(
            select(TutorAttempt.topic_id, func.count(TutorAttempt.id)).group_by(
                TutorAttempt.topic_id
            )
        )
        return {int(topic_id): int(n) for topic_id, n in rows}

    def _mastery_map(self) -> dict[int, TutorMastery]:
        return {m.topic_id: m for m in self.session.scalars(select(TutorMastery))}

    def mastery(self, include_archived: bool = False) -> list[schemas.MasteryOut]:
        """One row per topic in scope (active topics of active tracks, or all with
        `include_archived`), with the attempt count the profile's stats use."""
        rows = self._mastery_map()
        counts = self._attempt_counts()
        return [
            self._mastery_out(t, rows.get(t.id), counts.get(t.id, 0))
            for t in self._topic_rows(None, include_archived)
        ]

    def update_mastery(
        self, topic: str, level: int, notes: str | None = None, track: str | None = None
    ) -> schemas.MasteryOut:
        if level not in MASTERY_LABELS:
            raise ValueError("level must be between 0 and 4")
        t = self.resolve_topic(topic, track)
        m = self._mastery_row(t.id)
        m.level = level
        if notes is not None:
            m.notes = notes
        m.updated_at = now_utc()
        self.session.commit()
        return self._mastery_out(t, m, self._attempt_counts().get(t.id, 0))

    # --- progress -------------------------------------------------------------------
    def progress(self, include_archived: bool = False) -> schemas.ProgressOut:
        """Per-track progress (README "Progress") and the overall figure over ACTIVE tracks.
        Archived tracks are listed only with `include_archived`, with their frozen levels, and
        never count towards `overall`. Archived topics never count."""
        mastery = self._mastery_map()
        counts = self._attempt_counts()
        tracks: list[schemas.TrackProgressOut] = []
        exact: list[
            tuple[float | None, float]
        ] = []  # unrounded (progress, weight) of active tracks
        for track in self._track_rows(include_archived):
            live = [t for t in track.topics if t.active]
            levels = [mastery[t.id].level if t.id in mastery else 0 for t in live]
            seen = sum(
                1
                for t in live
                if t.id in mastery and (mastery[t.id].level > 0 or mastery[t.id].last_seen)
            )
            pct = progress.track_progress(levels, track.target_level)
            mean = progress.mean_level(levels)
            if track.status == TrackStatus.ACTIVE:
                exact.append((pct, track.weight))
            ordered = live + [t for t in track.topics if not t.active]
            tracks.append(
                schemas.TrackProgressOut(
                    id=track.id,
                    slug=track.slug,
                    name=track.name,
                    status=track.status,
                    colour=track.colour,
                    weight=track.weight,
                    target_level=track.target_level,
                    sort_order=track.sort_order,
                    progress=round(pct, 1) if pct is not None else None,
                    mean_level=round(mean, 2) if mean is not None else None,
                    topics=len(live),
                    topics_seen=seen,
                    attempts=sum(counts.get(t.id, 0) for t in live),
                    topic_levels=[
                        schemas.TopicLevelOut(
                            topic_id=t.id,
                            name=t.name,
                            slug=t.slug,
                            level=mastery[t.id].level if t.id in mastery else 0,
                            label=MASTERY_LABELS[mastery[t.id].level if t.id in mastery else 0],
                            attempts=counts.get(t.id, 0),
                            active=t.active,
                        )
                        for t in ordered
                    ],
                )
            )
        overall = progress.overall_progress(exact)
        return schemas.ProgressOut(
            computed_at=_local(now_utc()),
            day_key=today_key(),
            overall=round(overall, 1) if overall is not None else None,
            tracks=tracks,
            include_archived=include_archived,
        )

    # --- error tags -----------------------------------------------------------------
    def error_tag_counts(
        self,
        since: DayKey | None = None,
        last_n_sessions: int | None = None,
        include_archived: bool = False,
    ) -> schemas.ErrorTagCounts:
        stmt = select(TutorAttempt).join(TutorAttempt.topic).join(TutorTopic.track)
        if not include_archived:
            stmt = stmt.where(TutorTopic.active.is_(True), TutorTrack.status == TrackStatus.ACTIVE)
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
            self._require_live(self.resolve_topic(a.topic, a.track))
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
    """`data["tracks"]`: `[{name, description?, colour?, weight?, target_level?, plan_track_key?,
    topics: [name, …]}]`. Inserts missing tracks (by slug) and missing topics (by slug within the
    track); never changes existing rows. A legacy `data["topics"]` list of `{area, name}` is mapped
    through `legacy.classify`. Returns the number of rows inserted."""
    svc = TutorService(session)
    inserted = 0
    entries: list[dict[str, Any]] = list(data.get("tracks") or [])
    for entry in data.get("topics") or []:  # legacy seed shape
        track, name = legacy.classify(str(entry.get("area", "Code")), str(entry["name"]))
        bucket = next((e for e in entries if slugify(str(e["name"])) == track.slug), None)
        if bucket is None:
            bucket = {
                "name": track.name,
                "description": track.description,
                "plan_track_key": track.plan_track_key,
                "topics": [],
            }
            entries.append(bucket)
        bucket.setdefault("topics", []).append(name)
    existing = {t.slug: t for t in svc._track_rows(include_archived=True)}
    # A topic slug that exists in ANY track is left alone, so a topic moved to another track in
    # the app is not re-created in its seed track. (A renamed topic is a new slug: edit the yaml.)
    known_slugs = {t.slug for t in svc._topic_rows(None, include_archived=True)}
    for entry in entries:
        spec = schemas.TrackCreate.model_validate({k: v for k, v in entry.items() if k != "topics"})
        slug = slugify(spec.name)
        if slug not in existing:
            svc.add_track(spec)
            inserted += 1
        for name in entry.get("topics") or []:
            topic_slug = slugify(str(name))
            if topic_slug in known_slugs:
                continue
            svc.add_topic(slug, str(name))
            known_slugs.add(topic_slug)
            inserted += 1
    return inserted
