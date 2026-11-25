"""Planner service — public interface. Manual plans M1; rule-based generation M2.

Rules (see README):
- `save_plan` upserts the day's plan. Blocks with a known `id` are updated in place (status,
  session_id, actual_minutes and skip fields are preserved); blocks without an id are created as
  `planned`; existing blocks missing from the payload are deleted unless they are
  active/done/partial. Blocks are re-ordered by start_time; `planned_minutes = end − start`.
- `next_block` is the first `planned` block in plan order. `start_block` starts a focus session
  through sessions.service with the block's action as the intention.
- `skip_block` requires a reason and only works on planned blocks (finish an active block's
  session first).
- `smallest_next_action` inserts a short free-run block right before the stuck one and, by
  default, starts it immediately. The stuck block is left as it was.
- The SessionCompleted handler marks the linked block done/partial and records actual minutes.
- Plan status: draft until a block leaves `planned`, then active; closed once every block is
  done/partial/skipped.

Depends on sessions, practice, tracks and habits via their `service` modules only.
`now_utc`, `now_local` and `today_key` are imported by name so tests can monkeypatch them here.
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.core.clock import (
    DayKey,
    ensure_utc,
    now_local,
    now_utc,
    parse_day_key,
    rollover_hour,
    today_key,
    tz,
    week_bounds,
    week_key_for,
    weekday,
)
from backend.core.db import session_factory
from backend.core.domain_events import (
    BlockCompleted,
    BlockSkipped,
    BlockStarted,
    PlanCreated,
    SessionCompleted,
    TutorSessionEnded,
    TutorSessionStarted,
)
from backend.core.events import EventBus, bus
from backend.core.prefs import PrefsService
from backend.core.types import (
    WORK_BLOCK_KINDS,
    BlockKind,
    BlockStatus,
    PlanSource,
    PlanStatus,
    PresetKind,
    QuestionKind,
    SessionOutcome,
    SessionState,
    SkipReason,
)
from backend.modules.applications.service import ApplicationsService
from backend.modules.braingym.service import BraingymService
from backend.modules.habits.service import HabitsService
from backend.modules.planner import schemas
from backend.modules.planner.draft import (
    DEFAULT_PRESETS,
    Deadline,
    DraftInput,
    PresetLength,
    ReviewGroup,
    TrackInfo,
    build_draft,
)
from backend.modules.planner.models import Plan, PlanBlock, PlanBlockItem, PlanBlockTopic
from backend.modules.practice.service import PracticeService
from backend.modules.profile.service import ProfileService
from backend.modules.sessions.schemas import SessionStart, TimerPreset
from backend.modules.sessions.service import (
    SessionNotFoundError,
    SessionsService,
    SessionStateError,
)
from backend.modules.tracks.service import TrackNotFoundError, TracksService
from backend.modules.tutor.schemas import TopicOut, TutorSessionMode
from backend.modules.tutor.service import TopicNotFoundError, TutorService
from backend.modules.tutor.service import TrackNotFoundError as LearningTrackNotFoundError

logger = logging.getLogger(__name__)

MIN_WINDOW_MINUTES = 15
MVD_PREF = "minimum_viable_day"
DEFAULT_MVD: dict[str, Any] = {
    "questions": {"probability": 3, "leetcode": 1},
    "habits_all": True,
    "focus_minutes": 0,
}
TERMINAL_STATUSES: frozenset[BlockStatus] = frozenset(
    {BlockStatus.DONE, BlockStatus.PARTIAL, BlockStatus.SKIPPED, BlockStatus.MOVED}
)
LIVE_STATUSES: frozenset[BlockStatus] = frozenset(
    {BlockStatus.PLANNED, BlockStatus.ACTIVE, BlockStatus.DONE, BlockStatus.PARTIAL}
)
BLOCKING_KEPT_STATUSES: frozenset[BlockStatus] = frozenset(
    {BlockStatus.ACTIVE, BlockStatus.DONE, BlockStatus.PARTIAL}
)
SLOT_STEP_MINUTES = 5
MIN_REMAINDER_MINUTES = 5
"""A partial block with less than this left is not carried over (nothing worth moving)."""
DEFAULT_WINDOW = (time(9, 0), time(23, 0))
PROJECTS_TRACK = "projects"
"""Catch-all track for `project` blocks that name no specific project track."""
MIXED_TRACK_KINDS: frozenset[BlockKind] = frozenset({BlockKind.REVIEW})
"""Kinds whose topics may span several learning tracks: an evening recall block mixes them."""


@dataclass(frozen=True)
class TopicRef:
    """A resolved tutor topic as the planner stores it: opaque id, its track's slug, its slug."""

    topic_id: int
    track: str
    slug: str


@dataclass(frozen=True)
class _Links:
    """A block's resolved links. `topics` / `attempts` None = keep what the block has;
    `current` = the topics it has now (empty for a new block)."""

    topics: list[TopicRef] | None
    attempts: list[int] | None
    current: list[TopicRef]


DEADLINE_HORIZON_DAYS = 7
DROPPABLE_STATUSES: frozenset[BlockStatus] = frozenset({BlockStatus.PLANNED})
"""Only untouched blocks may be dropped by the editor: a skip is evidence and stays on record."""


class PlannerError(Exception):
    """Base class for errors raised by this service."""


class PlanNotFoundError(PlannerError, LookupError):
    """No plan for that day where one is required (→ 404)."""


class BlockNotFoundError(PlannerError, LookupError):
    """Unknown block id, or an id that is not part of the plan being saved (→ 404)."""


class BlockStateError(PlannerError):
    """The block is not in the state the operation needs (→ 409)."""


class RevisionConflictError(BlockStateError):
    """`expected_revision` is stale (→ 409 `revision_mismatch`); carries the current plan."""

    def __init__(self, message: str, current: schemas.DayPlanView) -> None:
        super().__init__(message)
        self.current = current
        self.current_revision = current.revision or 0


class OverlapError(BlockStateError):
    """A block would overlap a live block of the plan (→ 409 `overlap`)."""


# --- pure helpers ------------------------------------------------------------------


def implementation_intention(start: time, action: str, place: str | None) -> str:
    """BRIEF §3.6: "At [time] I will [specific action] at [place]"."""
    text = f"At {start:%H:%M} I will {action}"
    return f"{text} at {place}" if place else text


def _minutes_between(start: time, end: time) -> int:
    seconds = (end.hour * 3600 + end.minute * 60 + end.second) - (
        start.hour * 3600 + start.minute * 60 + start.second
    )
    return seconds // 60


def _validate_times(start: time, end: time) -> int:
    """Whole minutes from start to end; ValueError (→ 422) unless end is at least a minute later.
    A block may run past midnight as long as it ends before the rollover hour (same logical day)."""
    if end <= start:
        if end.hour < rollover_hour() <= start.hour:
            minutes = _minutes_between(start, end) + 24 * 60
        else:
            raise ValueError(
                "end_time must be after start_time (a block may cross midnight only if it ends "
                f"before the {rollover_hour():02d}:00 rollover)"
            )
    else:
        minutes = _minutes_between(start, end)
    if minutes < 1:
        raise ValueError("a block must be at least one minute long")
    return minutes


def _logical_minute(t: time) -> int:
    """Minutes since the day's start; times before the rollover hour are the END of the day."""
    minutes = t.hour * 60 + t.minute
    return minutes + 24 * 60 if t.hour < rollover_hour() else minutes


def _time_from_logical(minute: int) -> time:
    minute %= 24 * 60
    return time(minute // 60, minute % 60)


def _span(block: PlanBlock) -> tuple[int, int]:
    start = _logical_minute(block.start_time)
    return start, start + block.planned_minutes


def _span_of(start: time, end: time) -> tuple[int, int]:
    first = _logical_minute(start)
    return first, first + _validate_times(start, end)


def _label(start: time, end: time, title: str, status: BlockStatus | None = None) -> str:
    text = f"{start:%H:%M}\u2013{end:%H:%M} {title}"
    return f"{text} ({status.value})" if status is not None else text


def _touch(plan: Plan, now: datetime) -> None:
    """Every change to a plan or its blocks bumps the revision."""
    plan.updated_at = now
    plan.revision = (plan.revision or 0) + 1


def _row_to_in(row: PlanBlock, *, keep_id: bool) -> schemas.BlockIn:
    """A block row as editor input: the shape of the block without its history."""
    return schemas.BlockIn(
        learning_track=row.learning_track,
        mode=TutorSessionMode(row.mode) if row.mode else None,
        notes=row.notes,
        optional=row.optional,
        priority=row.priority,
        id=row.id if keep_id else None,
        start_time=row.start_time,
        end_time=row.end_time,
        track_key=row.track_key,
        action=row.action,
        place=row.place,
        kind=row.kind,
        preset=row.preset,
        review_item_ids=[],
    )


def _logical_order_key(block: PlanBlock) -> tuple[bool, time, time, int]:
    """Times before the rollover hour are the END of the logical day, not its start."""
    return (
        block.start_time.hour < rollover_hour(),
        block.start_time,
        block.end_time,
        block.id or 0,
    )


def _block_calendar_date(day: date, start: time) -> date:
    """Times before the rollover hour belong to the next calendar date of the logical day."""
    return day + timedelta(days=1) if start.hour < rollover_hour() else day


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _ordered(blocks: list[PlanBlock]) -> list[PlanBlock]:
    return sorted(blocks, key=lambda b: (b.order, b.id or 0))


def _renumber(blocks: list[PlanBlock]) -> None:
    for position, block in enumerate(blocks):
        block.order = position


def _refresh_plan_status(plan: Plan) -> None:
    """closed when every block is terminal; active once any block left `planned`; else draft.
    A plan without blocks keeps its status."""
    statuses = [b.status for b in plan.blocks]
    if not statuses:
        return
    if all(s in TERMINAL_STATUSES for s in statuses):
        plan.status = PlanStatus.CLOSED
    elif any(s != BlockStatus.PLANNED for s in statuses):
        plan.status = PlanStatus.ACTIVE
    else:
        plan.status = PlanStatus.DRAFT


def _to_out(block: PlanBlock) -> schemas.BlockOut:
    return schemas.BlockOut(
        id=block.id,
        plan_id=block.plan_id,
        order=block.order,
        start_time=block.start_time,
        end_time=block.end_time,
        planned_minutes=block.planned_minutes,
        track_key=block.track_key,
        action=block.action,
        place=block.place,
        kind=block.kind,
        preset=block.preset,
        status=block.status,
        skip_reason=block.skip_reason,
        skip_note=block.skip_note,
        session_id=block.session_id,
        actual_minutes=block.actual_minutes,
        review_item_ids=list(block.review_item_ids or []),
        implementation_intention=implementation_intention(
            block.start_time, block.action, block.place
        ),
        learning_track=block.learning_track,
        mode=TutorSessionMode(block.mode) if block.mode else None,
        notes=block.notes,
        optional=block.optional,
        priority=block.priority,
        status_note=block.status_note,
        moved_to_block_id=block.moved_to_block_id,
        actual_start=block.actual_start,
        actual_end=block.actual_end,
        external_id=block.external_id,
        topic_slugs=[t.topic_slug for t in block.topics],
        attempt_ids=[i.attempt_id for i in block.items],
    )


def _plan_out(plan: Plan) -> schemas.PlanOut:
    blocks = _ordered(list(plan.blocks))
    return schemas.PlanOut(
        id=plan.id,
        day_key=plan.day_key,
        status=plan.status,
        source=plan.source,
        available_minutes=plan.available_minutes,
        planned_minutes=sum(b.planned_minutes for b in blocks),
        blocks=[_to_out(b) for b in blocks],
        created_at=plan.created_at,
        updated_at=plan.updated_at,
        summary=plan.summary,
        work_window_start=plan.work_window_start,
        hard_stop=plan.hard_stop,
        deferred_notes=plan.deferred_notes,
        revision=plan.revision,
    )


class PlannerService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- helpers ---------------------------------------------------------------
    @staticmethod
    def _resolve_day(day_key: DayKey | None) -> DayKey:
        """None → today. Anything else must be a valid ISO date (ValueError otherwise)."""
        if day_key is None:
            return today_key()
        return parse_day_key(day_key).isoformat()

    def _plan_for_day(self, day: DayKey) -> Plan | None:
        stmt = (
            select(Plan)
            .options(
                selectinload(Plan.blocks).selectinload(PlanBlock.topics),
                selectinload(Plan.blocks).selectinload(PlanBlock.items),
            )
            .where(Plan.day_key == day)
        )
        return self.session.scalars(stmt).first()

    def _block(self, block_id: int) -> PlanBlock:
        row = self.session.get(PlanBlock, block_id)
        if row is None:
            raise BlockNotFoundError(f"block {block_id} not found")
        return row

    def _begin_session(self, block: PlanBlock) -> schemas.BlockOut:
        """Start a focus session for a planned block; the block becomes active. Pending changes
        (e.g. a freshly inserted block) are rolled back when sessions refuses to start."""
        if block.track_key is None or block.kind not in WORK_BLOCK_KINDS:
            raise BlockStateError(
                f"block {block.id} is a {block.kind.value} block without a track: it cannot "
                "start a focus session"
            )
        try:
            track = TracksService(self.session).get_track(block.track_key)
            started = SessionsService(self.session).start(
                SessionStart(
                    track_key=block.track_key,
                    intention=block.action,
                    preset=TimerPreset(kind=block.preset or track.default_preset),
                    plan_block_id=block.id,
                    planned_minutes=block.planned_minutes,
                )
            )
        except (TrackNotFoundError, SessionStateError):
            self.session.rollback()
            raise
        now = now_utc()
        block.status = BlockStatus.ACTIVE
        block.session_id = started.id
        block.actual_start = block.actual_start or now
        block.updated_at = now
        plan = block.plan
        _refresh_plan_status(plan)
        _touch(plan, now)
        self.session.commit()
        bus.publish(
            BlockStarted(
                block_id=block.id,
                plan_id=plan.id,
                track_key=block.track_key,
                session_id=started.id,
                day_key=plan.day_key,
            )
        )
        return _to_out(block)

    # --- M1 ---------------------------------------------------------------------
    def get_plan(self, day_key: DayKey | None = None) -> schemas.PlanOut | None:
        plan = self._plan_for_day(self._resolve_day(day_key))
        if plan is None:
            return None
        self._reconcile(plan)
        return _plan_out(plan)

    def _reconcile(self, plan: Plan) -> None:
        """Self-heal: an `active` block whose session already finished (the SessionCompleted
        handler failed, or the session was finished while the app was down) gets the outcome
        applied now; an active block whose session vanished goes back to planned."""
        changed = False
        for block in plan.blocks:
            if block.status != BlockStatus.ACTIVE:
                continue
            if block.session_id is None:
                continue  # made active by a tutor session, not a focus session
            try:
                session_out = SessionsService(self.session).get(block.session_id)
            except SessionNotFoundError:
                session_out = None
            if session_out is None:
                block.status = BlockStatus.PLANNED
                block.session_id = None
                block.updated_at = now_utc()
                changed = True
            elif session_out.state == SessionState.FINISHED and session_out.outcome is not None:
                completed = _apply_session_outcome(
                    block, session_out.outcome, session_out.actual_minutes or 0, now_utc()
                )
                changed = True
                if completed is not None:
                    self.session.commit()
                    bus.publish(completed)
        if changed:
            _refresh_plan_status(plan)
            _touch(plan, now_utc())
            self.session.commit()

    # --- day-plan helpers --------------------------------------------------------
    def _active_track_keys(self) -> list[str]:
        return [t.key for t in TracksService(self.session).list_tracks()]

    def _default_track(
        self, kind: BlockKind, learning_track: str | None, topics: list[TopicRef]
    ) -> str | None:
        """The track rule, kind first: `project` → `projects`; `admin` → no track; study, review
        and habit blocks through their learning track's `plan_track_key` (the block's
        `learning_track`, else its first topic's track). Only an active priority track qualifies;
        None when nothing can be derived."""
        if kind == BlockKind.ADMIN:
            return None
        active = set(self._active_track_keys())
        candidates: list[str] = []
        if kind == BlockKind.PROJECT:
            candidates.append(PROJECTS_TRACK)
        else:
            slug = learning_track or (topics[0].track if topics else None)
            if slug is not None:
                try:
                    key = TutorService(self.session).get_track(slug).plan_track_key
                except LearningTrackNotFoundError:
                    key = None
                if key:
                    candidates.append(key)
        return next((c for c in candidates if c in active), None)

    def _coerce_blocks(self, items: list[schemas.BlockIn]) -> list[schemas.BlockIn]:
        """A `track_key` that names no priority track but a learning track (the tutor's natural
        vocabulary, e.g. `ml-frameworks-pytorch`) is moved to `learning_track`, so the block's
        track_key derives from that track's plan_track_key."""
        priority = {t.key for t in TracksService(self.session).list_tracks(include_inactive=True)}
        out: list[schemas.BlockIn] = []
        for item in items:
            key = item.track_key
            if key is not None and key not in priority:
                try:
                    slug = TutorService(self.session).get_track(key).slug
                except LearningTrackNotFoundError:
                    slug = None
                if slug is not None:
                    item = item.model_copy(update={"track_key": None, "learning_track": slug})
            out.append(item)
        return out

    def _learning_track_slug(self, ref: str | None) -> str | None:
        """A learning-track reference (slug or name) as its slug; ValueError (422) when unknown."""
        if ref is None or not ref.strip():
            return None
        try:
            return TutorService(self.session).get_track(ref).slug
        except LearningTrackNotFoundError as exc:
            raise ValueError(str(exc.args[0])) from exc

    def _learning_track_for(
        self, item: schemas.BlockIn, existing: PlanBlock | None, topics: list[TopicRef]
    ) -> str | None:
        """The learning track a block records: the one sent (null clears it), else the stored
        one, else its first topic's track."""
        if "learning_track" in item.model_fields_set:
            slug = self._learning_track_slug(item.learning_track)
        else:
            slug = existing.learning_track if existing is not None else None
        if slug is None and topics:
            slug = topics[0].track
        return slug

    def _resolve_track(
        self,
        item: schemas.BlockIn,
        existing: PlanBlock | None,
        topics: list[TopicRef],
        warnings: list[str] | None,
    ) -> str | None:
        """The block's track: given (must exist), derived by the track rule, or None for non-work
        kinds and for admin blocks that were given none."""
        if item.kind not in WORK_BLOCK_KINDS:
            if item.track_key is not None and warnings is not None:
                warnings.append(
                    f"{_label(item.start_time, item.end_time, item.action)} is a "
                    f"{item.kind.value} block: its track was ignored"
                )
            return None
        if item.track_key is not None:
            try:
                TracksService(self.session).get_track(item.track_key)
            except TrackNotFoundError as exc:
                raise TrackNotFoundError(
                    f"unknown track_key {item.track_key!r}; priority tracks: "
                    f"{', '.join(self._active_track_keys())}. A learning track (list_tracks) "
                    "belongs in learning_track"
                ) from exc
            return item.track_key
        learning = self._learning_track_for(item, existing, topics)
        derived = self._default_track(item.kind, learning, topics)
        if derived is None and existing is not None and existing.kind == item.kind:
            derived = existing.track_key
        if derived is None and item.kind != BlockKind.ADMIN:
            hint = (
                f"learning track {learning!r} has no active plan_track_key"
                if learning is not None
                else "give learning_track, topic_slugs or track_key"
            )
            raise ValueError(
                f"track_key is required for {item.kind.value} blocks ({hint}); "
                f"active tracks: {', '.join(self._active_track_keys())}"
            )
        return derived

    @staticmethod
    def _lookup_topic(
        tutor: TutorService, ref: str, track: str | None, bad: list[str], other: list[str]
    ) -> TopicOut | None:
        """One topic reference looked up across all tracks, so a slug that lives in another track
        is found (and reported as a mismatch) rather than called unknown. A bare slug that exists
        in several tracks is disambiguated by the block's learning track."""
        try:
            return tutor.resolve_topic_slug(ref)
        except (TopicNotFoundError, LearningTrackNotFoundError):
            bad.append(ref)
            return None
        except ValueError as ambiguous:
            if track is not None:
                try:
                    return tutor.resolve_topic_slug(ref, track)
                except (TopicNotFoundError, LearningTrackNotFoundError, ValueError):
                    pass
            other.append(str(ambiguous))
            return None

    def _resolve_links(
        self, items: list[schemas.BlockIn], existing: list[PlanBlock | None]
    ) -> list[_Links]:
        """Topic references → `TopicRef`s and attempt ids, validated against the tutor module.
        `None` stays `None` (keep the block's links). Problems raise one ValueError listing them,
        each case separately: a reference that matches nothing ("unknown topic slug(s): …"); an
        archived topic or track ("archived topic(s): …; restore_topic (or restore_track) to plan
        them"); a topic from another learning track than the block's ("topic(s) … (track a)
        don't match block track b") — allowed for `MIXED_TRACK_KINDS` (review); a bare slug that
        exists in several tracks; an unknown attempt id."""
        tutor = TutorService(self.session)
        bad_topics: list[str] = []
        archived: list[str] = []
        other: list[str] = []
        mismatches: list[str] = []
        known = {
            t.id: t
            for t in tutor.topics_by_ids(
                [lt.topic_id for row in existing if row is not None for lt in row.topics]
            )
        }
        out: list[_Links] = []
        for item, row in zip(items, existing, strict=True):
            current = [
                TopicRef(t.topic_id, known[t.topic_id].track, known[t.topic_id].slug)
                if t.topic_id in known
                else TopicRef(t.topic_id, "none", t.topic_slug)
                for t in (row.topics if row is not None else [])
            ]
            attempts = None if item.attempt_ids is None else list(dict.fromkeys(item.attempt_ids))
            if item.topic_slugs is None:
                out.append(_Links(None, attempts, current))
                continue
            home: str | None
            if "learning_track" in item.model_fields_set:
                home = self._learning_track_slug(item.learning_track)
            else:
                home = row.learning_track if row is not None else None
            refs: list[TopicRef] = []
            for ref in item.topic_slugs:
                topic = self._lookup_topic(tutor, ref, home, bad_topics, other)
                if topic is None:
                    continue
                if topic.archived:
                    archived.append(f"{topic.track}:{topic.slug}")
                    continue
                if all(topic.id != r.topic_id for r in refs):
                    refs.append(TopicRef(topic.id, topic.track, topic.slug))
            out.append(_Links(refs, attempts, current))
            if item.kind in MIXED_TRACK_KINDS or not refs:
                continue
            if home is None:
                home = refs[0].track
                where = f"block track {home} (taken from its first topic, as the block has none)"
            else:
                where = f"block track {home}"
            foreign: dict[str, list[str]] = {}
            for r in refs:
                if r.track != home:
                    foreign.setdefault(r.track, []).append(r.slug)
            mismatches.extend(
                f"topic(s) {', '.join(slugs)} (track {track}) don't match {where}"
                for track, slugs in foreign.items()
            )
        wanted = sorted({a for item in items for a in item.attempt_ids or []})
        found = {a.id for a in tutor.attempts_by_ids(wanted)}
        missing = [a for a in wanted if a not in found]
        problems = list(other)
        if bad_topics:
            problems.append(f"unknown topic slug(s): {', '.join(dict.fromkeys(bad_topics))}")
        if archived:
            problems.append(
                f"archived topic(s): {', '.join(dict.fromkeys(archived))}; restore_topic (or "
                "restore_track) to plan them"
            )
        problems.extend(mismatches)
        if missing:
            problems.append(f"unknown attempt id(s): {', '.join(str(a) for a in missing)}")
        if problems:
            raise ValueError("; ".join(problems))
        return out

    @staticmethod
    def _apply_links(
        row: PlanBlock, topics: list[TopicRef] | None, attempts: list[int] | None
    ) -> None:
        if topics is not None:
            wanted = {t.topic_id: t for t in topics}
            for t in list(row.topics):
                if t.topic_id not in wanted:
                    row.topics.remove(t)
                else:
                    t.topic_slug = wanted[t.topic_id].slug
            have = {t.topic_id for t in row.topics}
            for ref in topics:
                if ref.topic_id not in have:
                    row.topics.append(PlanBlockTopic(topic_id=ref.topic_id, topic_slug=ref.slug))
        if attempts is not None:
            for i in list(row.items):
                if i.attempt_id not in attempts:
                    row.items.remove(i)
            have_ids = {i.attempt_id for i in row.items}
            for attempt_id in attempts:
                if attempt_id not in have_ids:
                    row.items.append(PlanBlockItem(attempt_id=attempt_id))

    def _release_moved_sources(
        self, dropped: list[PlanBlock], now: datetime, warnings: list[str] | None = None
    ) -> None:
        """Dropping a block that is the copy of a moved/carried-over block gives the source its
        work back: a `moved` source becomes `planned` again, a `partial` source loses its
        "remainder moved" link. Otherwise the carried work would vanish from both days."""
        ids = [b.id for b in dropped if b.id is not None]
        if not ids:
            return
        sources = list(
            self.session.scalars(select(PlanBlock).where(PlanBlock.moved_to_block_id.in_(ids)))
        )
        for src in sources:
            src.moved_to_block_id = None
            if src.status == BlockStatus.MOVED:
                src.status = BlockStatus.PLANNED
            elif src.status == BlockStatus.PARTIAL and (src.status_note or "").startswith(
                "remainder moved to "
            ):
                src.status_note = None
            src.updated_at = now
            _refresh_plan_status(src.plan)
            _touch(src.plan, now)
            if warnings is not None:
                warnings.append(
                    f"{_label(src.start_time, src.end_time, src.action)} on {src.plan.day_key} "
                    "was carried over here; its copy was dropped, so it is planned there again"
                )

    @staticmethod
    def _apply_fields(
        row: PlanBlock, item: schemas.BlockIn, *, is_new: bool, learning_track: str | None
    ) -> None:
        """Day-plan fields: a field the editor did not send keeps the stored value on an existing
        block; new blocks take the schema defaults. `learning_track` is the resolved slug."""
        sent = item.model_fields_set
        if is_new or "notes" in sent:
            row.notes = item.notes
        if is_new or "optional" in sent:
            row.optional = item.optional
        if is_new or "priority" in sent:
            row.priority = item.priority
        row.learning_track = learning_track
        if is_new or "mode" in sent:
            row.mode = item.mode.value if item.mode else None

    @staticmethod
    def _topics_for(links: _Links) -> list[TopicRef]:
        """The topics the block will have: the ones being set, else the ones it keeps."""
        return list(links.topics) if links.topics is not None else list(links.current)

    def save_plan(self, data: schemas.PlanSave) -> schemas.PlanOut:
        """Upsert the day's plan. Blocks are re-ordered by start_time. Publishes PlanCreated."""
        data.blocks = self._coerce_blocks(data.blocks)
        day = self._resolve_day(data.day_key)
        plan = self._plan_for_day(day)
        if (
            plan is not None
            and data.expected_revision is not None
            and data.expected_revision != plan.revision
        ):
            raise RevisionConflictError(
                f"the plan for {day} is at revision {plan.revision}, not "
                f"{data.expected_revision}: it changed since you loaded it",
                self.day_view(day),
            )
        existing = {} if plan is None else {b.id: b for b in plan.blocks}
        wanted_ids = {item.id for item in data.blocks if item.id is not None}
        unknown = wanted_ids - existing.keys()
        if unknown:
            raise BlockNotFoundError(
                f"block(s) {sorted(unknown)} are not part of the plan for {day}"
            )
        minutes: list[int] = []
        for item in data.blocks:
            minutes.append(_validate_times(item.start_time, item.end_time))
        rows = [existing.get(item.id) if item.id is not None else None for item in data.blocks]
        links = self._resolve_links(data.blocks, rows)
        tracks = [
            self._resolve_track(item, row, self._topics_for(link), None)
            for item, row, link in zip(data.blocks, rows, links, strict=True)
        ]
        learning = [
            self._learning_track_for(item, row, self._topics_for(link))
            for item, row, link in zip(data.blocks, rows, links, strict=True)
        ]

        now = now_utc()
        created = plan is None
        if plan is None:
            available = (
                data.available_minutes
                if data.available_minutes is not None
                else PrefsService(self.session).budget_minutes(weekday(day))
            )
            plan = Plan(
                day_key=day,
                status=PlanStatus.DRAFT,
                source=data.source,
                available_minutes=available,
                revision=0,
                created_at=now,
                updated_at=now,
            )
            self.session.add(plan)
        else:
            plan.source = data.source
            if data.available_minutes is not None:
                plan.available_minutes = data.available_minutes
        for name in ("summary", "work_window_start", "hard_stop", "deferred_notes"):
            value = getattr(data, name)
            if value is not None:
                setattr(plan, name, value)
        _touch(plan, now)

        dropped = [
            row
            for row in plan.blocks
            if row.id not in wanted_ids and row.status in DROPPABLE_STATUSES
        ]
        self._release_moved_sources(dropped, now)
        for row in dropped:
            plan.blocks.remove(row)
        for item, planned, track, link, lt in zip(
            data.blocks, minutes, tracks, links, learning, strict=True
        ):
            is_new = item.id is None
            if is_new:
                row = PlanBlock(status=BlockStatus.PLANNED, created_at=now)
                plan.blocks.append(row)
            else:
                assert item.id is not None
                row = existing[item.id]
            row.start_time = item.start_time
            row.end_time = item.end_time
            row.planned_minutes = planned
            row.track_key = track
            row.action = item.action
            row.place = item.place
            row.kind = item.kind
            row.preset = item.preset
            row.review_item_ids = list(item.review_item_ids)
            self._apply_fields(row, item, is_new=is_new, learning_track=lt)
            self._apply_links(row, link.topics, link.attempts)
            row.updated_at = now
        self.session.flush()
        _renumber(sorted(plan.blocks, key=_logical_order_key))
        _refresh_plan_status(plan)
        self.session.commit()
        if created:
            bus.publish(
                PlanCreated(
                    plan_id=plan.id,
                    day_key=day,
                    source=plan.source.value,
                    blocks=len(plan.blocks),
                    planned_minutes=sum(b.planned_minutes for b in plan.blocks),
                )
            )
        return _plan_out(plan)

    def copy_plan(self, data: schemas.PlanCopyRequest) -> schemas.PlanOut:
        """Copies every block of `from_day_key` into `to_day_key` as new planned blocks (statuses,
        sessions and skip reasons are not copied). Existing blocks on the target are kept, except
        untouched planned ones when `replace` is set. 404 when the source day has no plan."""
        if data.from_day_key == data.to_day_key:
            raise ValueError("from_day_key and to_day_key must differ")
        source = self._plan_for_day(data.from_day_key)
        if source is None:
            raise PlanNotFoundError(f"no plan for {data.from_day_key}")
        target = self._plan_for_day(data.to_day_key)
        blocks: list[schemas.BlockIn] = []
        if target is not None and not data.replace:
            blocks.extend(
                _row_to_in(row, keep_id=True)
                for row in _ordered(target.blocks)
                if row.status == BlockStatus.PLANNED
            )
        blocks.extend(_row_to_in(row, keep_id=False) for row in _ordered(source.blocks))
        return self.save_plan(
            schemas.PlanSave(
                day_key=data.to_day_key,
                blocks=blocks,
                available_minutes=source.available_minutes if target is None else None,
                source=PlanSource.MANUAL,
            )
        )

    def delete_plan(self, day_key: DayKey | None = None) -> None:
        """Deletes the day's plan and every block (done/skipped history included — this is the
        explicit "start over" action). 404 when there is no plan; 409 while a block is active."""
        day = self._resolve_day(day_key)
        plan = self._plan_for_day(day)
        if plan is None:
            raise PlanNotFoundError(f"no plan for {day}")
        self._reconcile(plan)
        if any(b.status == BlockStatus.ACTIVE for b in plan.blocks):
            raise BlockStateError("a block is active: finish its session before deleting the plan")
        self._release_moved_sources(list(plan.blocks), now_utc())
        self.session.delete(plan)
        self.session.commit()

    def next_block(self, day_key: DayKey | None = None) -> schemas.NextBlock:
        """First block with status planned, in plan order (the 'Start next block' target)."""
        day = self._resolve_day(day_key)
        plan = self._plan_for_day(day)
        if plan is not None:
            self._reconcile(plan)
        planned = (
            []
            if plan is None
            else _ordered(
                [
                    b
                    for b in plan.blocks
                    if b.status == BlockStatus.PLANNED
                    and b.kind in WORK_BLOCK_KINDS
                    and b.track_key is not None
                ]
            )
        )
        if not planned:
            return schemas.NextBlock(block=None, starts_in_minutes=None, is_overdue=False)
        block = planned[0]
        now = now_local()
        start_at = datetime.combine(
            _block_calendar_date(parse_day_key(day), block.start_time),
            block.start_time,
            tzinfo=now.tzinfo,
        )
        delta = start_at.astimezone(UTC) - now.astimezone(UTC)
        starts_in = math.floor(delta.total_seconds() / 60)
        return schemas.NextBlock(
            block=_to_out(block), starts_in_minutes=starts_in, is_overdue=starts_in < 0
        )

    def start_block(self, block_id: int) -> schemas.BlockOut:
        """Calls sessions.start with the block's action as intention. Publishes BlockStarted."""
        block = self._block(block_id)
        if block.status != BlockStatus.PLANNED:
            raise BlockStateError(f"block {block_id} is {block.status.value}, not planned")
        return self._begin_session(block)

    def skip_block(self, block_id: int, data: schemas.SkipRequest) -> schemas.BlockOut:
        """Honest skip: reason required. Publishes BlockSkipped."""
        block = self._block(block_id)
        if block.status == BlockStatus.ACTIVE:
            self._reconcile(block.plan)
        if block.status == BlockStatus.ACTIVE:
            raise BlockStateError(f"block {block_id} is active: finish its session first")
        if block.status != BlockStatus.PLANNED:
            raise BlockStateError(f"block {block_id} is {block.status.value}, not planned")
        now = now_utc()
        block.status = BlockStatus.SKIPPED
        block.skip_reason = data.reason
        block.skip_note = data.note
        block.updated_at = now
        plan = block.plan
        _refresh_plan_status(plan)
        _touch(plan, now)
        self.session.commit()
        bus.publish(
            BlockSkipped(
                block_id=block.id,
                plan_id=plan.id,
                track_key=block.track_key,
                reason=data.reason,
                note=data.note,
                planned_minutes=block.planned_minutes,
                day_key=plan.day_key,
            )
        )
        return _to_out(block)

    def smallest_next_action(
        self, block_id: int, data: schemas.SmallestNextAction
    ) -> schemas.BlockOut:
        """Inserts a short block before the stuck one and (optionally) starts it. Returns the
        new block; the stuck block is untouched. Also the path the CoachAgent's accepted
        proposal takes."""
        stuck = self._block(block_id)
        if stuck.track_key is None:
            raise BlockStateError(f"block {block_id} has no track: there is no smaller version")
        plan = stuck.plan
        now = now_utc()
        local = now_local()
        start = local.time().replace(second=0, microsecond=0)
        end = (local + timedelta(minutes=data.minutes)).time().replace(second=0, microsecond=0)
        new = PlanBlock(
            start_time=start,
            end_time=end,
            planned_minutes=data.minutes,
            track_key=stuck.track_key,
            action=data.text,
            place=stuck.place,
            kind=BlockKind.FOCUS,
            preset=PresetKind.FREE,
            status=BlockStatus.PLANNED,
            review_item_ids=[],
            created_at=now,
            updated_at=now,
        )
        ordered = _ordered(list(plan.blocks))
        ordered.insert(ordered.index(stuck), new)
        plan.blocks.append(new)
        _renumber(ordered)
        _touch(plan, now)
        self.session.flush()
        if data.start_now:
            return self._begin_session(new)
        self.session.commit()
        return _to_out(new)

    def mvd_status(self, day_key: DayKey | None = None) -> schemas.MvdStatus:
        """Minimum viable day: prefs['minimum_viable_day'] vs practice/habits/sessions actuals."""
        day = self._resolve_day(day_key)
        cfg = PrefsService(self.session).get(MVD_PREF, DEFAULT_MVD)
        if not isinstance(cfg, dict):
            cfg = DEFAULT_MVD
        requirements: list[schemas.MvdRequirement] = []

        questions = cfg.get("questions")
        if isinstance(questions, dict) and questions:
            counts = PracticeService(self.session).counts_by_kind(day)
            for kind_name, raw_target in questions.items():
                target = _as_int(raw_target)
                if target <= 0:
                    continue
                try:
                    actual = counts.get(QuestionKind(str(kind_name)), 0)
                except ValueError:
                    actual = 0  # unknown kind in prefs: shown, never met, so the typo is visible
                requirements.append(
                    schemas.MvdRequirement(
                        label=f"{target} {kind_name} question{'s' if target != 1 else ''}",
                        target=target,
                        actual=actual,
                        met=actual >= target,
                    )
                )

        if bool(cfg.get("habits_all", True)):
            checked, total = HabitsService(self.session).checked_count(day)
            requirements.append(
                schemas.MvdRequirement(
                    label="all habits checked", target=total, actual=checked, met=checked >= total
                )
            )

        focus_target = _as_int(cfg.get("focus_minutes", 0))
        if focus_target > 0:
            focus = SessionsService(self.session).today_summary(day).focus_minutes
            requirements.append(
                schemas.MvdRequirement(
                    label=f"{focus_target} focus minutes",
                    target=focus_target,
                    actual=focus,
                    met=focus >= focus_target,
                )
            )

        return schemas.MvdStatus(
            day_key=day, requirements=requirements, met=all(r.met for r in requirements)
        )

    def completion_stats(self, start: DayKey, end: DayKey) -> schemas.CompletionStats:
        """Blocks of every plan whose day_key is in [start, end] (inclusive)."""
        start_key = self._resolve_day(start)
        end_key = self._resolve_day(end)
        if start_key > end_key:
            raise ValueError("start must not be after end")
        stmt = (
            select(PlanBlock)
            .join(PlanBlock.plan)
            .where(Plan.day_key >= start_key, Plan.day_key <= end_key)
        )
        # Work-kind blocks only (breaks/meals are not commitments). A `moved` block was planned
        # for that day and not done on it, so it stays in the denominator and is reported.
        blocks = [b for b in self.session.scalars(stmt).all() if b.kind in WORK_BLOCK_KINDS]
        by_status = Counter(b.status for b in blocks)
        done = by_status[BlockStatus.DONE]
        partial = by_status[BlockStatus.PARTIAL]
        planned = len(blocks)
        reasons = Counter(
            b.skip_reason
            for b in blocks
            if b.status == BlockStatus.SKIPPED and b.skip_reason is not None
        )
        return schemas.CompletionStats(
            start=start_key,
            end=end_key,
            planned=planned,
            done=done,
            partial=partial,
            skipped=by_status[BlockStatus.SKIPPED],
            moved=by_status[BlockStatus.MOVED],
            completion_rate=round((done + 0.5 * partial) / planned, 4) if planned else 0.0,
            planned_minutes=sum(b.planned_minutes for b in blocks),
            actual_minutes=sum(
                b.actual_minutes or 0
                for b in blocks
                if b.status in (BlockStatus.DONE, BlockStatus.PARTIAL)
            ),
            top_skip_reasons=sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0].value)),
        )

    # --- day plans (2026-11) -------------------------------------------------------
    def _window(self, plan: Plan | None) -> schemas.EffectiveWindow:
        """The plan's work window when both ends are set, else prefs `plan_window`."""
        if plan is not None and plan.work_window_start is not None and plan.hard_stop is not None:
            return schemas.EffectiveWindow(
                start=plan.work_window_start, end=plan.hard_stop, from_plan=True
            )
        raw = PrefsService(self.session).get("plan_window", {})
        raw = raw if isinstance(raw, dict) else {}
        try:
            start = time.fromisoformat(str(raw.get("start", DEFAULT_WINDOW[0].isoformat())))
            end = time.fromisoformat(str(raw.get("end", DEFAULT_WINDOW[1].isoformat())))
        except ValueError:
            start, end = DEFAULT_WINDOW
        if end <= start:
            start, end = DEFAULT_WINDOW
        return schemas.EffectiveWindow(start=start, end=end, from_plan=False)

    def _planned_datetime(self, plan: Plan, at: time) -> datetime:
        """The aware-UTC instant of a wall-clock time inside the plan's logical day."""
        local_date = _block_calendar_date(parse_day_key(plan.day_key), at)
        return datetime.combine(local_date, at, tzinfo=tz()).astimezone(UTC)

    def _focus_session_running(self, block: PlanBlock) -> bool:
        if block.session_id is None:
            return False
        try:
            out = SessionsService(self.session).get(block.session_id)
        except SessionNotFoundError:
            return False
        return out.state != SessionState.FINISHED

    def set_day(self, data: schemas.DayPlanSet) -> schemas.DayPlanView:
        """Idempotent replace of a day's planned blocks (README "set_day")."""
        data.blocks = self._coerce_blocks(data.blocks)
        day = self._resolve_day(data.day_key)
        oldest = parse_day_key(today_key()) - timedelta(days=schemas.MAX_PLAN_AGE_DAYS)
        if parse_day_key(day) < oldest:
            raise ValueError(
                f"{day} is more than {schemas.MAX_PLAN_AGE_DAYS} days in the past: "
                "past days cannot be re-planned"
            )
        plan = self._plan_for_day(day)
        if plan is not None:
            self._reconcile(plan)
            if data.expected_revision is not None and data.expected_revision != plan.revision:
                raise RevisionConflictError(
                    f"the plan for {day} is at revision {plan.revision}, not "
                    f"{data.expected_revision}: it changed since you read it",
                    self.day_view(day),
                )
        window_start = data.work_window_start or (plan.work_window_start if plan else None)
        hard_stop = data.hard_stop or (plan.hard_stop if plan else None)
        if (
            window_start is not None
            and hard_stop is not None
            and _logical_minute(window_start) >= _logical_minute(hard_stop)
        ):
            raise ValueError("work_window_start must be before hard_stop")

        spans = [_span_of(b.start_time, b.end_time) for b in data.blocks]
        links = self._resolve_links(data.blocks, [None] * len(data.blocks))
        warnings: list[str] = []
        overlaps: list[str] = []
        for i, first in enumerate(data.blocks):
            for j in range(i + 1, len(data.blocks)):
                second = data.blocks[j]
                if spans[i][0] < spans[j][1] and spans[j][0] < spans[i][1]:
                    overlaps.append(
                        f"{_label(first.start_time, first.end_time, first.action)} ↔ "
                        f"{_label(second.start_time, second.end_time, second.action)}"
                    )
        if overlaps:
            raise ValueError("blocks overlap: " + "; ".join(overlaps))
        kept = [b for b in (plan.blocks if plan else []) if b.status != BlockStatus.PLANNED]
        conflicts = [
            f"{_label(new.start_time, new.end_time, new.action)} ↔ "
            f"{_label(old.start_time, old.end_time, old.action, old.status)}"
            for new, span in zip(data.blocks, spans, strict=True)
            for old in kept
            if old.status in BLOCKING_KEPT_STATUSES
            and span[0] < _span(old)[1]
            and _span(old)[0] < span[1]
        ]
        if conflicts:
            raise OverlapError(
                "new blocks overlap blocks that already started or finished: "
                + "; ".join(conflicts)
            )

        tracks = [
            self._resolve_track(item, None, self._topics_for(link), warnings)
            for item, link in zip(data.blocks, links, strict=True)
        ]
        learning = [
            self._learning_track_for(item, None, self._topics_for(link))
            for item, link in zip(data.blocks, links, strict=True)
        ]
        for item, kind_track in zip(data.blocks, tracks, strict=True):
            if kind_track is None or item.kind not in WORK_BLOCK_KINDS:
                continue
            title = _label(item.start_time, item.end_time, item.action)
            if window_start is not None and _logical_minute(item.start_time) < _logical_minute(
                window_start
            ):
                warnings.append(f"{title} is outside the work window")
            if hard_stop is not None and _span_of(item.start_time, item.end_time)[
                1
            ] > _logical_minute(hard_stop):
                warnings.append(f"{title} ends after the {hard_stop:%H:%M} hard stop")
        usage: Counter[int] = Counter()
        for row in kept:
            usage.update(i.attempt_id for i in row.items)
        for link in links:
            usage.update(link.attempts or [])
        warnings.extend(
            f"attempt {attempt_id} is linked to {n} blocks"
            for attempt_id, n in sorted(usage.items())
            if n > 1
        )

        now = now_utc()
        created = plan is None
        if plan is None:
            plan = Plan(
                day_key=day,
                status=PlanStatus.DRAFT,
                source=data.source,
                available_minutes=PrefsService(self.session).budget_minutes(weekday(day)),
                revision=0,
                created_at=now,
                updated_at=now,
            )
            self.session.add(plan)
        else:
            plan.source = data.source
        for name in ("summary", "deferred_notes"):  # "" clears, None keeps
            value = getattr(data, name)
            if value is not None:
                setattr(plan, name, value.strip() or None)
        for name in ("work_window_start", "hard_stop"):
            value = getattr(data, name)
            if value is not None:
                setattr(plan, name, value)
        dropped = [row for row in plan.blocks if row.status == BlockStatus.PLANNED]
        self._release_moved_sources(dropped, now, warnings)
        for row in dropped:
            plan.blocks.remove(row)
        for item, span, track, link, lt in zip(
            data.blocks, spans, tracks, links, learning, strict=True
        ):
            row = PlanBlock(
                status=BlockStatus.PLANNED,
                start_time=item.start_time,
                end_time=item.end_time,
                planned_minutes=span[1] - span[0],
                track_key=track,
                action=item.action,
                place=item.place,
                kind=item.kind,
                preset=item.preset,
                review_item_ids=list(item.review_item_ids),
                created_at=now,
                updated_at=now,
            )
            plan.blocks.append(row)
            self._apply_fields(row, item, is_new=True, learning_track=lt)
            self._apply_links(row, link.topics, link.attempts)
        self.session.flush()
        _renumber(sorted(plan.blocks, key=_logical_order_key))
        _refresh_plan_status(plan)
        _touch(plan, now)
        self.session.commit()
        if created:
            bus.publish(
                PlanCreated(
                    plan_id=plan.id,
                    day_key=day,
                    source=plan.source.value,
                    blocks=len(plan.blocks),
                    planned_minutes=sum(b.planned_minutes for b in plan.blocks),
                )
            )
        view = self.day_view(day)
        view.warnings = warnings
        return view

    def day_view(self, day_key: DayKey | None = None) -> schemas.DayPlanView:
        """The plan (or `exists=false`) with links resolved, coverage and totals."""
        day = self._resolve_day(day_key)
        plan = self._plan_for_day(day)
        if plan is not None:
            self._reconcile(plan)
        rows = _ordered(list(plan.blocks)) if plan is not None else []
        tutor = TutorService(self.session)
        due = tutor.due_items(day)
        is_today = day == today_key()
        attempts = {
            a.id: a
            for a in tutor.attempts_by_ids(sorted({i.attempt_id for b in rows for i in b.items}))
        }
        superseders = {
            a.id: a
            for a in tutor.attempts_by_ids(
                [a.superseded_by for a in attempts.values() if a.superseded_by is not None]
            )
        }
        sessions = tutor.sessions_for_blocks([b.id for b in rows])
        mastery = {m.topic_id: m for m in tutor.mastery(include_archived=True)}

        def covered(attempt_id: int, block: PlanBlock) -> bool:
            attempt = attempts.get(attempt_id)
            if attempt is None or attempt.superseded_by is None:
                return False
            newer = superseders.get(attempt.superseded_by)
            return newer is not None and newer.session_id in {
                s.id for s in sessions.get(block.id, [])
            }

        def topic_out(row_topic: PlanBlockTopic) -> schemas.BlockTopicOut:
            seen = mastery.get(row_topic.topic_id)
            if seen is not None:
                return schemas.BlockTopicOut(
                    topic_id=seen.topic_id,
                    track=seen.track,
                    slug=seen.slug,
                    name=seen.topic,
                    level=seen.level,
                    label=seen.label,
                    archived=seen.archived,
                )
            return schemas.BlockTopicOut(
                topic_id=row_topic.topic_id,
                track="none",
                slug=row_topic.topic_slug,
                name=row_topic.topic_slug,
                level=0,
                label="Unseen",
                archived=True,
            )

        window_start = plan.work_window_start if plan else None
        hard_stop = plan.hard_stop if plan else None
        day_blocks: list[schemas.DayBlockOut] = []
        for row in rows:
            is_work = row.kind in WORK_BLOCK_KINDS
            items = []
            for link in row.items:
                a = attempts.get(link.attempt_id)
                if a is None:
                    continue
                items.append(
                    schemas.BlockItemOut(
                        attempt_id=a.id,
                        track=a.track,
                        topic=a.topic,
                        item=a.item,
                        next_due=a.next_due,
                        due=a.superseded_by is None and a.next_due <= day,
                        covered=covered(a.id, row),
                    )
                )
            day_blocks.append(
                schemas.DayBlockOut(
                    **_to_out(row).model_dump(),
                    topics=[topic_out(t) for t in row.topics],
                    items=items,
                    tutor_sessions=[
                        schemas.BlockTutorSessionOut(
                            tutor_session_id=s.id,
                            mode=s.mode,
                            goal=s.goal,
                            started_at=s.started_at,
                            ended_at=s.ended_at,
                            attempts=s.summary.attempts if s.summary else 0,
                        )
                        for s in sessions.get(row.id, [])
                    ],
                    outside_window=bool(
                        is_work
                        and window_start is not None
                        and _logical_minute(row.start_time) < _logical_minute(window_start)
                    ),
                    after_hard_stop=bool(
                        is_work
                        and hard_stop is not None
                        and _span(row)[1] > _logical_minute(hard_stop)
                    ),
                )
            )

        current: int | None = None
        if is_today:
            now_minute = _logical_minute(now_local().time())
            for row in rows:
                if row.status in (BlockStatus.SKIPPED, BlockStatus.MOVED):
                    continue
                start, end = _span(row)
                if start <= now_minute < end:
                    current = row.id
                    break

        linked = {i.attempt_id for b in rows for i in b.items}
        covered_ids = {i.attempt_id for b in rows for i in b.items if covered(i.attempt_id, b)}
        due_ids = {d.attempt_id for d in due}
        # A covered item is superseded, so `due_items()` no longer lists it: count it back into
        # the day's total and its scheduled part, or the numbers would shrink as work gets done.
        coverage = schemas.Coverage(
            due_items_total=len(due_ids | covered_ids),
            scheduled=len((due_ids & linked) | covered_ids),
            covered=len(covered_ids),
            unscheduled=[
                schemas.DueItemSummary(
                    attempt_id=d.attempt_id,
                    track=d.track,
                    topic=d.topic,
                    item=d.item,
                    next_due=d.next_due,
                    days_overdue=d.days_overdue,
                )
                for d in due
                if d.attempt_id not in linked
            ],
        )
        counted = [
            b
            for b in rows
            if b.kind in WORK_BLOCK_KINDS
            and b.status not in (BlockStatus.SKIPPED, BlockStatus.MOVED)
        ]
        by_track: Counter[str] = Counter()
        by_kind: Counter[str] = Counter()
        for b in counted:
            by_track[b.learning_track or "none"] += b.planned_minutes
            by_kind[b.kind.value] += b.planned_minutes
        totals = schemas.Totals(
            planned_minutes=sum(b.planned_minutes for b in counted),
            done_minutes=sum(
                b.actual_minutes or 0
                for b in rows
                if b.status in (BlockStatus.DONE, BlockStatus.PARTIAL)
            ),
            by_track=dict(by_track),
            by_kind=dict(by_kind),
        )
        return schemas.DayPlanView(
            day_key=day,
            exists=plan is not None,
            is_today=is_today,
            plan_id=plan.id if plan else None,
            status=plan.status if plan else None,
            source=plan.source if plan else None,
            revision=plan.revision if plan else None,
            summary=plan.summary if plan else None,
            work_window_start=window_start,
            hard_stop=hard_stop,
            deferred_notes=plan.deferred_notes if plan else None,
            available_minutes=plan.available_minutes if plan else None,
            updated_at=plan.updated_at if plan else None,
            window=self._window(plan),
            blocks=day_blocks,
            current_block_id=current,
            coverage=coverage,
            totals=totals,
        )

    def _block_view(self, block_id: int, day: DayKey) -> schemas.DayBlockOut:
        """One block as `day_view` serialises it, read fresh after a commit, so a block response
        can never disagree with the day plan (links resolved, window flags, tutor sessions)."""
        for out in self.day_view(day).blocks:
            if out.id == block_id:
                return out
        raise BlockNotFoundError(f"block {block_id} not found")

    def get_block(self, block_id: int) -> schemas.DayBlockOut:
        block = self._block(block_id)
        return self._block_view(block_id, block.plan.day_key)

    def update_block(self, block_id: int, data: schemas.BlockUpdate) -> schemas.DayBlockOut:
        """Edit one block in place; only the fields sent change (README "update_block"). Returns
        the block re-read through the day-view serializer."""
        block = self._block(block_id)
        plan = block.plan
        if block.status == BlockStatus.ACTIVE:
            self._reconcile(plan)
        sent = data.model_fields_set
        current = block.status
        target = BlockStatus(data.status) if data.status is not None else current

        if target != current:
            if target == BlockStatus.PLANNED:
                # undo: done/partial/skipped, or an active block without a running focus
                # session (e.g. its tutor session was deleted)
                allowed = current in (TERMINAL_STATUSES - {BlockStatus.MOVED}) | {
                    BlockStatus.ACTIVE
                }
            else:
                allowed = current in (BlockStatus.PLANNED, BlockStatus.ACTIVE, BlockStatus.PARTIAL)
            if not allowed:
                raise BlockStateError(
                    f"block {block_id} is {current.value}: it cannot become {target.value}"
                )
            if current == BlockStatus.ACTIVE and self._focus_session_running(block):
                raise BlockStateError(f"block {block_id} is active: finish its session first")
            if target == BlockStatus.PLANNED and block.moved_to_block_id is not None:
                raise BlockStateError(
                    f"block {block_id}'s remainder was carried over (block "
                    f"{block.moved_to_block_id}); undo or drop that copy instead"
                )

        start = data.start_time or block.start_time
        end = data.end_time or block.end_time
        times_changed = (data.start_time is not None or data.end_time is not None) and (
            (start, end) != (block.start_time, block.end_time)
        )
        minutes = block.planned_minutes
        if data.start_time is not None or data.end_time is not None:
            minutes = _validate_times(start, end)
        if times_changed or (target == BlockStatus.PLANNED and current != target):
            first = _logical_minute(start)
            clashes = [
                f"{_label(start, end, data.action or block.action)} ↔ "
                f"{_label(o.start_time, o.end_time, o.action, o.status)}"
                for o in plan.blocks
                if o.id != block.id
                and o.status in LIVE_STATUSES
                and first < _span(o)[1]
                and _span(o)[0] < first + minutes
            ]
            if clashes:
                raise OverlapError("block overlaps: " + "; ".join(clashes))

        link_fields: dict[str, Any] = {}
        if "learning_track" in sent:
            link_fields["learning_track"] = data.learning_track
        link_input = schemas.BlockIn(
            start_time=start,
            end_time=end,
            action=block.action,
            kind=block.kind,
            topic_slugs=data.topic_slugs,
            attempt_ids=data.attempt_ids,
            **link_fields,
        )
        (links,) = self._resolve_links([link_input], [block])
        topics, attempts = links.topics, links.attempts
        learning_track = self._learning_track_for(link_input, block, self._topics_for(links))

        now = now_utc()
        events: list[BlockCompleted | BlockSkipped] = []
        if target != current:
            block.status = target
            if target == BlockStatus.PLANNED:
                block.actual_start = None
                block.actual_end = None
                block.actual_minutes = None
                block.status_note = None
                block.skip_reason = None
                block.skip_note = None
            elif target == BlockStatus.SKIPPED:
                block.skip_reason = SkipReason.OTHER
                block.skip_note = data.status_note if "status_note" in sent else block.status_note
                events.append(
                    BlockSkipped(
                        block_id=block.id,
                        plan_id=plan.id,
                        track_key=block.track_key,
                        reason=SkipReason.OTHER,
                        note=block.skip_note,
                        planned_minutes=block.planned_minutes,
                        day_key=plan.day_key,
                    )
                )
            else:
                # `actual_start` is never invented: it stays null unless a session set it.
                block.actual_end = block.actual_end or now
                events.append(
                    BlockCompleted(
                        block_id=block.id,
                        plan_id=plan.id,
                        track_key=block.track_key,
                        planned_minutes=block.planned_minutes,
                        actual_minutes=block.actual_minutes or 0,
                        partial=target == BlockStatus.PARTIAL,
                        day_key=plan.day_key,
                    )
                )
        if "status_note" in sent:
            block.status_note = data.status_note
        if "notes" in sent:
            block.notes = data.notes
        if data.action is not None:
            block.action = data.action
        if data.optional is not None:
            block.optional = data.optional
        if data.priority is not None:
            block.priority = data.priority
        block.learning_track = learning_track
        if "mode" in sent:
            block.mode = data.mode.value if data.mode else None
        if data.start_time is not None or data.end_time is not None:
            block.start_time = start
            block.end_time = end
            block.planned_minutes = minutes
        self._apply_links(block, topics, attempts)
        block.updated_at = now
        self.session.flush()
        _renumber(sorted(plan.blocks, key=_logical_order_key))
        _refresh_plan_status(plan)
        _touch(plan, now)
        day = plan.day_key
        self.session.commit()
        for event in events:
            bus.publish(event)
        return self._block_view(block_id, day)

    def _find_slot(
        self, block: PlanBlock, target: Plan | None, source: Plan, to_day: DayKey, length: int
    ) -> tuple[time, time]:
        """The block's own slot (for `length` minutes) when free, else the first free slot of
        that length."""
        live = [_span(b) for b in (target.blocks if target else []) if b.status in LIVE_STATUSES]
        floor = 0
        if to_day == today_key():
            floor = -(-_logical_minute(now_local().time()) // SLOT_STEP_MINUTES) * SLOT_STEP_MINUTES

        def free(first: int) -> bool:
            return all(not (first < e and s < first + length) for s, e in live)

        own = _logical_minute(block.start_time)
        if own >= floor and free(own):
            return block.start_time, _time_from_logical(own + length)
        window = self._window(target if target is not None else source)
        cursor = max(_logical_minute(window.start), floor)
        cursor = -(-cursor // SLOT_STEP_MINUTES) * SLOT_STEP_MINUTES
        end_limit = _logical_minute(window.end)
        while cursor + length <= end_limit:
            if free(cursor):
                return _time_from_logical(cursor), _time_from_logical(cursor + length)
            cursor += SLOT_STEP_MINUTES
        raise BlockStateError(f"no free slot of {length} minutes on {to_day}")

    def _move_one(
        self,
        block: PlanBlock,
        to_day: DayKey,
        start: time | None,
        end: time | None,
        now: datetime,
        created_plans: list[Plan],
    ) -> PlanBlock:
        """Copy `block` to `to_day` and mark the original; no commit. Raises before changing
        anything when the block cannot be moved or placed."""
        source = block.plan
        if to_day == source.day_key:
            raise ValueError("to_day_key must differ from the block's day")
        if block.status not in (BlockStatus.PLANNED, BlockStatus.PARTIAL):
            raise BlockStateError(
                f"block {block.id} is {block.status.value}: only planned and partial blocks "
                "can be moved"
            )
        if block.kind not in WORK_BLOCK_KINDS:
            raise BlockStateError("breaks and meals are not carried over")
        if block.moved_to_block_id is not None:
            raise BlockStateError(f"block {block.id} was already carried over")
        if (start is None) != (end is None):
            raise ValueError("start_time and end_time must be given together")
        # A partial block carries only what is left of it (planned minus worked minutes).
        remainder = block.planned_minutes
        if block.status == BlockStatus.PARTIAL:
            remainder = block.planned_minutes - (block.actual_minutes or 0)
            if remainder < MIN_REMAINDER_MINUTES:
                raise BlockStateError(
                    f"block {block.id} already had its planned minutes worked "
                    f"({block.actual_minutes or 0}/{block.planned_minutes}); nothing to carry over"
                )
        target = self._plan_for_day(to_day)
        if start is not None and end is not None:
            first, last = _span_of(start, end)
            clashes = [
                f"{_label(start, end, block.action)} ↔ "
                f"{_label(o.start_time, o.end_time, o.action, o.status)}"
                for o in (target.blocks if target else [])
                if o.status in LIVE_STATUSES and first < _span(o)[1] and _span(o)[0] < last
            ]
            if clashes:
                raise OverlapError("block overlaps: " + "; ".join(clashes))
            new_start, new_end, minutes = start, end, last - first
        else:
            new_start, new_end = self._find_slot(block, target, source, to_day, remainder)
            minutes = remainder
        if target is None:
            target = Plan(
                day_key=to_day,
                status=PlanStatus.DRAFT,
                source=PlanSource.CARRYOVER,
                available_minutes=PrefsService(self.session).budget_minutes(weekday(to_day)),
                work_window_start=source.work_window_start,
                hard_stop=source.hard_stop,
                revision=0,
                created_at=now,
                updated_at=now,
            )
            self.session.add(target)
            created_plans.append(target)
        copy = PlanBlock(
            start_time=new_start,
            end_time=new_end,
            planned_minutes=minutes,
            track_key=block.track_key,
            action=block.action,
            place=block.place,
            kind=block.kind,
            preset=block.preset,
            status=BlockStatus.PLANNED,
            review_item_ids=list(block.review_item_ids or []),
            notes=block.notes,
            learning_track=block.learning_track,
            mode=block.mode,
            optional=block.optional,
            priority=block.priority,
            created_at=now,
            updated_at=now,
        )
        target.blocks.append(copy)
        for t in block.topics:
            copy.topics.append(PlanBlockTopic(topic_id=t.topic_id, topic_slug=t.topic_slug))
        for i in block.items:
            copy.items.append(PlanBlockItem(attempt_id=i.attempt_id))
        self.session.flush()
        block.moved_to_block_id = copy.id
        if block.status == BlockStatus.PLANNED:
            block.status = BlockStatus.MOVED
        else:
            block.status_note = f"remainder moved to {to_day}"
        block.updated_at = now
        _renumber(sorted(target.blocks, key=_logical_order_key))
        for plan in (source, target):
            _refresh_plan_status(plan)
            _touch(plan, now)
        return copy

    def move_block(self, block_id: int, data: schemas.BlockMove) -> schemas.MoveResult:
        block = self._block(block_id)
        if block.status == BlockStatus.ACTIVE:
            self._reconcile(block.plan)
        now = now_utc()
        created: list[Plan] = []
        try:
            copy = self._move_one(
                block,
                self._resolve_day(data.to_day_key),
                data.start_time,
                data.end_time,
                now,
                created,
            )
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        self._publish_created(created)
        return schemas.MoveResult(original=_to_out(block), moved_to=_to_out(copy))

    @staticmethod
    def _publish_created(plans: list[Plan]) -> None:
        for plan in plans:
            bus.publish(
                PlanCreated(
                    plan_id=plan.id,
                    day_key=plan.day_key,
                    source=plan.source.value,
                    blocks=len(plan.blocks),
                    planned_minutes=sum(b.planned_minutes for b in plan.blocks),
                )
            )

    def carry_over(self, data: schemas.CarryOverRequest) -> schemas.CarryOverResult:
        """`move_block` for every planned/partial work block of `from_day_key`."""
        from_day = self._resolve_day(data.from_day_key)
        to_day = self._resolve_day(data.to_day_key)
        if from_day == to_day:
            raise ValueError("from_day_key and to_day_key must differ")
        source = self._plan_for_day(from_day)
        if source is None:
            raise PlanNotFoundError(f"no plan for {from_day}")
        self._reconcile(source)
        now = now_utc()
        created: list[Plan] = []
        moved: list[tuple[PlanBlock, PlanBlock]] = []
        unmoved: list[schemas.UnmovedBlock] = []
        try:
            for block in _ordered(list(source.blocks)):
                if (
                    block.status not in (BlockStatus.PLANNED, BlockStatus.PARTIAL)
                    or block.kind not in WORK_BLOCK_KINDS
                    or block.moved_to_block_id is not None
                ):
                    continue
                try:
                    copy = self._move_one(block, to_day, None, None, now, created)
                except BlockStateError as exc:
                    unmoved.append(schemas.UnmovedBlock(block=_to_out(block), reason=str(exc)))
                else:
                    moved.append((block, copy))
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        self._publish_created(created)
        target = self._plan_for_day(to_day)
        return schemas.CarryOverResult(
            from_day_key=from_day,
            to_day_key=to_day,
            moved=[schemas.MoveResult(original=_to_out(o), moved_to=_to_out(c)) for o, c in moved],
            unmoved=unmoved,
            plan=_plan_out(target) if target is not None else None,
        )

    def export_day(self, day_key: DayKey | None = None) -> list[schemas.CalendarEvent]:
        """One calendar event per work-kind block (the sync seam; nothing calls it yet)."""
        plan = self._plan_for_day(self._resolve_day(day_key))
        if plan is None:
            return []
        events: list[schemas.CalendarEvent] = []
        for block in _ordered(list(plan.blocks)):
            if block.kind not in WORK_BLOCK_KINDS:
                continue
            local_date = _block_calendar_date(parse_day_key(plan.day_key), block.start_time)
            start = datetime.combine(local_date, block.start_time, tzinfo=tz())
            events.append(
                schemas.CalendarEvent(
                    uid=f"focusos-block-{block.id}",
                    block_id=block.id,
                    external_id=block.external_id,
                    start=start,
                    end=start + timedelta(minutes=block.planned_minutes),
                    title=block.action,
                    description=block.notes,
                    kind=block.kind,
                    status=block.status,
                )
            )
        return events

    # --- M2 ---------------------------------------------------------------------
    def generate_draft(self, data: schemas.GenerateRequest) -> schemas.GenerateResult:
        """Rule-based draft: tier weights × weekly-target deficit, due reviews, deadlines, budget,
        best focus hours for Tier 1, protected Tier 3 minutes. Source = RULE, status = DRAFT."""
        day = self._resolve_day(data.day_key)
        prefs = PrefsService(self.session)
        budget = (
            data.available_minutes
            if data.available_minutes is not None
            else prefs.budget_minutes(weekday(day))
        )
        if budget < 0:
            raise ValueError("available_minutes must not be negative")
        window = prefs.get("plan_window", {})
        window = window if isinstance(window, dict) else {}
        window_start = data.window_start or time.fromisoformat(str(window.get("start", "09:00")))
        window_end = data.window_end or time.fromisoformat(str(window.get("end", "23:00")))
        if window_end <= window_start:
            raise ValueError("window_end must be after window_start")
        if day == today_key():
            # Today's draft starts from now (rounded up to 5 minutes), not the window start.
            local = now_local()
            now_min = (
                local.hour * 60 + local.minute + (1 if local.second or local.microsecond else 0)
            )
            start_min = -(-now_min // 5) * 5
            if start_min > window_start.hour * 60 + window_start.minute:
                if start_min >= 24 * 60:
                    raise ValueError("the planning window for today has already closed")
                window_start = time(start_min // 60, start_min % 60)
            if (
                window_end.hour * 60
                + window_end.minute
                - (window_start.hour * 60 + window_start.minute)
                < MIN_WINDOW_MINUTES
            ):
                raise ValueError("the planning window for today has already closed")

        plan = self._plan_for_day(day)
        if plan is not None:
            self._reconcile(plan)
            if any(b.status != BlockStatus.PLANNED for b in plan.blocks):
                raise BlockStateError(f"the plan for {day} is in progress; edit it instead")
            if not data.replace:
                what = (
                    "a manual plan"
                    if plan.source == PlanSource.MANUAL
                    else "a rule-generated draft"
                )
                raise BlockStateError(
                    f"{what} for {day} already exists; pass replace=true to regenerate it"
                )

        draft = build_draft(self._draft_input(day, budget, window_start, window_end, data.top3))
        saved = self.save_plan(
            schemas.PlanSave(
                day_key=day,
                blocks=draft.blocks,
                available_minutes=budget,
                source=PlanSource.RULE,
            )
        )
        return schemas.GenerateResult(
            plan=saved, unplaced_top3=draft.unplaced_top3, dropped_minutes=draft.dropped_minutes
        )

    def _draft_input(
        self, day: DayKey, budget: int, window_start: time, window_end: time, top3: list[str]
    ) -> DraftInput:
        prefs = PrefsService(self.session)
        week_start, _ = week_bounds(week_key_for(day))
        # One definition of "done this week": focus sessions + curriculum/project logs + brain-gym
        # logs, ISO week up to and including the plan day.
        done: dict[str, int] = {
            m.track_key: m.minutes for m in SessionsService(self.session).by_track(week_start, day)
        }
        for source in (
            TracksService(self.session).log_minutes_by_track(week_start, day),
            BraingymService(self.session).minutes_by_track(week_start, day),
        ):
            for key, minutes in source.items():
                done[key] = done.get(key, 0) + minutes
        presets = dict(DEFAULT_PRESETS)
        raw_presets = prefs.get("presets", {})
        if isinstance(raw_presets, dict):
            for kind in PresetKind:
                value = raw_presets.get(kind.value)
                if isinstance(value, dict):
                    base = DEFAULT_PRESETS[kind]
                    presets[kind] = PresetLength(
                        _as_int(value.get("work"), base.work) or base.work,
                        _as_int(value.get("break"), base.rest),
                    )
        tracks = [
            TrackInfo(
                key=t.key,
                name=t.name,
                tier=t.tier,
                weight=t.weight,
                weekly_target=t.weekly_target_minutes,
                preset=t.default_preset,
                done_minutes=done.get(t.key, 0),
            )
            for t in TracksService(self.session).list_tracks()
        ]
        practice = PracticeService(self.session)
        by_kind: dict[str, list[int]] = {}
        for item in practice.due_reviews(day, 500):
            by_kind.setdefault(item.question.kind.value, []).append(item.id)
        mvd = prefs.get(MVD_PREF, DEFAULT_MVD)
        questions = mvd.get("questions", {}) if isinstance(mvd, dict) else {}
        raw_weights = prefs.get("tier_weights", {})
        weights = {1: 1.0, 2: 0.5, 3: 0.2}
        if isinstance(raw_weights, dict):
            for tier in weights:
                weights[tier] = _as_float(raw_weights.get(str(tier)), weights[tier])
        applications = ApplicationsService(self.session)
        hours = ProfileService(self.session).best_hours()
        return DraftInput(
            day_key=day,
            budget=budget,
            window_start=window_start,
            window_end=window_end,
            tracks=tracks,
            presets=presets,
            reviews=[ReviewGroup(kind, tuple(ids)) for kind, ids in by_kind.items()],
            mvd_questions={str(k): _as_int(v) for k, v in questions.items()},
            sent_today=applications.sent_count(day),
            applications_per_day=_as_int(prefs.get("applications_per_day", 1), 1),
            deadlines=[
                Deadline(a.company, a.role, a.deadline)
                for a in applications.unsent_deadlines(day, DEADLINE_HORIZON_DAYS)
                if a.deadline is not None
            ],
            tier_weights=weights,
            tier3_protected_minutes=_as_int(prefs.get("tier3_protected_minutes", 20), 20),
            top3=list(top3),
            best_hours=list(hours.hours),
            best_hours_confidence=hours.confidence,
        )


# --- events -----------------------------------------------------------------------


def _apply_session_outcome(
    block: PlanBlock, outcome: SessionOutcome, actual_minutes: int, now: datetime
) -> BlockCompleted | None:
    """done → done; partial → partial (half credit, disclosed in the UI); abandoned → back to
    planned with NO credit, so it must be redone or skipped with an honest reason."""
    plan = block.plan
    block.updated_at = now
    _touch(plan, now)
    if outcome == SessionOutcome.ABANDONED:
        block.status = BlockStatus.PLANNED
        block.session_id = None
        block.actual_minutes = None
        block.actual_start = None
        _refresh_plan_status(plan)
        return None
    partial = outcome == SessionOutcome.PARTIAL
    block.status = BlockStatus.PARTIAL if partial else BlockStatus.DONE
    block.actual_minutes = actual_minutes
    block.actual_end = block.actual_end or now
    _refresh_plan_status(plan)
    return BlockCompleted(
        block_id=block.id,
        plan_id=plan.id,
        track_key=block.track_key,
        planned_minutes=block.planned_minutes,
        actual_minutes=actual_minutes,
        partial=partial,
        day_key=plan.day_key,
    )


def on_session_completed(event: SessionCompleted) -> None:
    """Applies the session outcome to the linked active block (see _apply_session_outcome) and
    publishes BlockCompleted for done/partial. Own session; never raises."""
    if event.plan_block_id is None:
        return
    try:
        with session_factory()() as session:
            block = session.get(PlanBlock, event.plan_block_id)
            if block is None or block.status != BlockStatus.ACTIVE:
                return
            completed = _apply_session_outcome(
                block, event.outcome, event.actual_minutes, now_utc()
            )
            session.commit()
        if completed is not None:
            bus.publish(completed)
    except Exception:
        logger.exception(
            "planner: SessionCompleted handler failed for block %s", event.plan_block_id
        )


def on_tutor_session_started(event: TutorSessionStarted) -> None:
    """The linked block becomes active (from planned/partial) and gets `actual_start`; other
    statuses only get `actual_start`. Own session; never raises."""
    if event.plan_block_id is None:
        return
    try:
        with session_factory()() as session:
            block = session.get(PlanBlock, event.plan_block_id)
            if block is None:
                return
            now = now_utc()
            block.actual_start = block.actual_start or now
            if block.status in (BlockStatus.PLANNED, BlockStatus.PARTIAL):
                block.status = BlockStatus.ACTIVE
            block.updated_at = now
            _refresh_plan_status(block.plan)
            _touch(block.plan, now)
            session.commit()
    except Exception:
        logger.exception(
            "planner: TutorSessionStarted handler failed for block %s", event.plan_block_id
        )


def on_tutor_session_ended(event: TutorSessionEnded) -> None:
    """Closes an active block (no running focus session) as `block_status` (default done) and
    records `actual_end` / `actual_minutes`. Own session; never raises."""
    if event.plan_block_id is None:
        return
    try:
        outgoing: BlockCompleted | BlockSkipped | None = None
        with session_factory()() as session:
            block = session.get(PlanBlock, event.plan_block_id)
            if block is None or block.status != BlockStatus.ACTIVE:
                return
            service = PlannerService(session)
            if service._focus_session_running(block):
                return
            plan = block.plan
            now = now_utc()
            ended = ensure_utc(event.ended_at) if event.ended_at is not None else now
            minutes = 0
            try:
                started = TutorService(session).get_session(event.session_id).started_at
                minutes = max(0, round((ended - ensure_utc(started)).total_seconds() / 60))
                block.actual_start = block.actual_start or ensure_utc(started)
            except LookupError:
                pass
            wanted = event.block_status if event.block_status in _ENDED_STATUSES else "done"
            block.status = BlockStatus(wanted)
            block.actual_end = ended
            block.actual_minutes = (block.actual_minutes or 0) + minutes
            block.updated_at = now
            if block.status == BlockStatus.SKIPPED:
                block.skip_reason = SkipReason.OTHER
                outgoing = BlockSkipped(
                    block_id=block.id,
                    plan_id=plan.id,
                    track_key=block.track_key,
                    reason=SkipReason.OTHER,
                    note=block.skip_note,
                    planned_minutes=block.planned_minutes,
                    day_key=plan.day_key,
                )
            else:
                outgoing = BlockCompleted(
                    block_id=block.id,
                    plan_id=plan.id,
                    track_key=block.track_key,
                    planned_minutes=block.planned_minutes,
                    actual_minutes=block.actual_minutes,
                    partial=block.status == BlockStatus.PARTIAL,
                    day_key=plan.day_key,
                )
            _refresh_plan_status(plan)
            _touch(plan, now)
            session.commit()
        if outgoing is not None:
            bus.publish(outgoing)
    except Exception:
        logger.exception(
            "planner: TutorSessionEnded handler failed for block %s", event.plan_block_id
        )


_ENDED_STATUSES = frozenset({"done", "partial", "skipped"})


def register_events(bus: EventBus) -> None:
    """Subscribes to SessionCompleted and the tutor session start/end events."""
    bus.subscribe(SessionCompleted, on_session_completed)
    bus.subscribe(TutorSessionStarted, on_tutor_session_started)
    bus.subscribe(TutorSessionEnded, on_tutor_session_ended)
