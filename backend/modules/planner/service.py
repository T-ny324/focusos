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
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.core.clock import (
    DayKey,
    now_local,
    now_utc,
    parse_day_key,
    rollover_hour,
    today_key,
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
)
from backend.core.events import EventBus, bus
from backend.core.prefs import PrefsService
from backend.core.types import (
    BlockKind,
    BlockStatus,
    PlanSource,
    PlanStatus,
    PresetKind,
    QuestionKind,
    SessionOutcome,
    SessionState,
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
from backend.modules.planner.models import Plan, PlanBlock
from backend.modules.practice.service import PracticeService
from backend.modules.profile.service import ProfileService
from backend.modules.sessions.schemas import SessionStart, TimerPreset
from backend.modules.sessions.service import (
    SessionNotFoundError,
    SessionsService,
    SessionStateError,
)
from backend.modules.tracks.service import TrackNotFoundError, TracksService

logger = logging.getLogger(__name__)

MIN_WINDOW_MINUTES = 15
MVD_PREF = "minimum_viable_day"
DEFAULT_MVD: dict[str, Any] = {
    "questions": {"probability": 3, "leetcode": 1},
    "habits_all": True,
    "focus_minutes": 0,
}
TERMINAL_STATUSES: frozenset[BlockStatus] = frozenset(
    {BlockStatus.DONE, BlockStatus.PARTIAL, BlockStatus.SKIPPED}
)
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


def _row_to_in(row: PlanBlock, *, keep_id: bool) -> schemas.BlockIn:
    """A block row as editor input: the shape of the block without its history."""
    return schemas.BlockIn(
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
        stmt = select(Plan).options(selectinload(Plan.blocks)).where(Plan.day_key == day)
        return self.session.scalars(stmt).first()

    def _block(self, block_id: int) -> PlanBlock:
        row = self.session.get(PlanBlock, block_id)
        if row is None:
            raise BlockNotFoundError(f"block {block_id} not found")
        return row

    def _begin_session(self, block: PlanBlock) -> schemas.BlockOut:
        """Start a focus session for a planned block; the block becomes active. Pending changes
        (e.g. a freshly inserted block) are rolled back when sessions refuses to start."""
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
        block.updated_at = now
        plan = block.plan
        _refresh_plan_status(plan)
        plan.updated_at = now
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
            session_out = None
            if block.session_id is not None:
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
            plan.updated_at = now_utc()
            self.session.commit()

    def save_plan(self, data: schemas.PlanSave) -> schemas.PlanOut:
        """Upsert the day's plan. Blocks are re-ordered by start_time. Publishes PlanCreated."""
        day = self._resolve_day(data.day_key)
        tracks = TracksService(self.session)
        minutes: list[int] = []
        for item in data.blocks:
            minutes.append(_validate_times(item.start_time, item.end_time))
            tracks.get_track(item.track_key)

        plan = self._plan_for_day(day)
        existing = {} if plan is None else {b.id: b for b in plan.blocks}
        wanted_ids = {item.id for item in data.blocks if item.id is not None}
        unknown = wanted_ids - existing.keys()
        if unknown:
            raise BlockNotFoundError(
                f"block(s) {sorted(unknown)} are not part of the plan for {day}"
            )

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
                created_at=now,
                updated_at=now,
            )
            self.session.add(plan)
        else:
            plan.source = data.source
            if data.available_minutes is not None:
                plan.available_minutes = data.available_minutes
            plan.updated_at = now

        for row in list(plan.blocks):
            if row.id not in wanted_ids and row.status in DROPPABLE_STATUSES:
                plan.blocks.remove(row)
        for item, planned in zip(data.blocks, minutes, strict=True):
            if item.id is None:
                row = PlanBlock(status=BlockStatus.PLANNED, created_at=now)
                plan.blocks.append(row)
            else:
                row = existing[item.id]
            row.start_time = item.start_time
            row.end_time = item.end_time
            row.planned_minutes = planned
            row.track_key = item.track_key
            row.action = item.action
            row.place = item.place
            row.kind = item.kind
            row.preset = item.preset
            row.review_item_ids = list(item.review_item_ids)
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
            else _ordered([b for b in plan.blocks if b.status == BlockStatus.PLANNED])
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
        plan.updated_at = now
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
        plan.updated_at = now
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
        blocks = list(self.session.scalars(stmt).all())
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
            completion_rate=round((done + 0.5 * partial) / planned, 4) if planned else 0.0,
            planned_minutes=sum(b.planned_minutes for b in blocks),
            actual_minutes=sum(
                b.actual_minutes or 0
                for b in blocks
                if b.status in (BlockStatus.DONE, BlockStatus.PARTIAL)
            ),
            top_skip_reasons=sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0].value)),
        )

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
    plan.updated_at = now
    if outcome == SessionOutcome.ABANDONED:
        block.status = BlockStatus.PLANNED
        block.session_id = None
        block.actual_minutes = None
        _refresh_plan_status(plan)
        return None
    partial = outcome == SessionOutcome.PARTIAL
    block.status = BlockStatus.PARTIAL if partial else BlockStatus.DONE
    block.actual_minutes = actual_minutes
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


def register_events(bus: EventBus) -> None:
    """Subscribes to SessionCompleted to mark the linked block done/partial. M1."""
    bus.subscribe(SessionCompleted, on_session_completed)
