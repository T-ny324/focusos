"""CoachAgent (M1).

- `next_action` (ctx.block_id set): the 2-minute version of a skipped/stalled block, as a
  `NEXT_ACTION` proposal that, when accepted, becomes a 5-minute block via
  `planner.smallest_next_action`.
- `observation` (day only): one blunt, specific sentence about the day at shutdown.

`PlannerService` and the other services are looked up on this module at call time so tests can
replace them with fakes.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.clock import DayKey, today_key
from backend.core.types import AgentName, BlockStatus, ProposalKind, SkipReason, TrackKey
from backend.modules.agents.agents.base import (
    Agent,
    AgentInputError,
    ProposalDraft,
    ask_for_text,
)
from backend.modules.agents.prompts import load_prompt
from backend.modules.agents.providers.base import LLMProvider
from backend.modules.agents.schemas import AgentContext
from backend.modules.habits.service import HabitsService
from backend.modules.planner.service import PlannerService
from backend.modules.practice.service import PracticeService
from backend.modules.review.service import ReviewService
from backend.modules.sessions.service import SessionsService
from backend.modules.tracks.service import TrackNotFoundError, TracksService

NEXT_ACTION_MINUTES = 5
NEXT_ACTION_MAX_CHARS = 200
OBSERVATION_MAX_CHARS = 300


class ObservationFacts(BaseModel):
    """Everything the observation is built from; stored verbatim in the proposal payload."""

    day_key: DayKey
    focus_minutes: int = 0
    target_minutes: int = 0
    sessions: int = 0
    distractions: int = 0
    avg_focus_rating: float | None = None
    blocks_planned: int = 0
    blocks_done: int = 0
    blocks_partial: int = 0
    blocks_skipped: int = 0
    top_skip_reasons: list[tuple[str, int]] = Field(default_factory=list)
    skipped_tracks: list[str] = Field(default_factory=list)  # track name per skipped block
    questions_total: int = 0
    questions_by_kind: dict[str, int] = Field(default_factory=dict)
    habits_checked: int = 0
    habits_total: int = 0
    day_rating: int | None = None
    lesson: str | None = None


# --- rule-based texts ---------------------------------------------------------


def rule_next_action(reason: SkipReason, action: str, track_name: str) -> str:
    match reason:
        case SkipReason.TIRED:
            return (
                f"Open {track_name} and do only the first 2 minutes of: {action}. "
                "Stop when the 5-minute timer ends."
            )
        case SkipReason.AVOIDED:
            return (
                f"The 2-minute version: open the material for '{action}' and write one "
                "sentence saying what the very first step is."
            )
        case SkipReason.UNCLEAR:
            return (
                f"Write one line describing what 'done' looks like for: {action}. "
                "Then do a 5-minute timer on that line."
            )
        case SkipReason.INTERRUPTED:
            return f"Restart with the smallest piece of: {action} — the first item only."
        case _:
            return f"Do the first 2 minutes of: {action}."


def rule_observation(f: ObservationFacts) -> str:
    """One sentence, chosen by priority. Numbers, not cheerleading."""
    if f.blocks_skipped >= 2:
        return _skip_sentence(f)
    if f.target_minutes > 0 and f.focus_minutes < 0.5 * f.target_minutes:
        return (
            f"Focus {f.focus_minutes} of {f.target_minutes} min; {f.questions_total} questions "
            f"logged; {f.habits_checked}/{f.habits_total} habits."
        )
    if f.questions_total == 0:
        return "No questions logged today; Tier 1 did not happen."
    if f.distractions >= 5:
        return (
            f"{f.distractions} distractions across {f.sessions} sessions — "
            "your environment, not your willpower."
        )
    blocks = f"{f.blocks_done}/{f.blocks_planned} blocks" if f.blocks_planned else "No plan"
    return (
        f"{blocks}, {f.focus_minutes} focus min, {f.questions_total} questions, "
        f"{f.habits_checked}/{f.habits_total} habits."
    )


def _skip_sentence(f: ObservationFacts) -> str:
    n = f.blocks_skipped
    group = "both" if n == 2 else "all"
    parts = [f"You skipped {n} of {f.blocks_planned} blocks"]
    if f.top_skip_reasons:
        reason, count = f.top_skip_reasons[0]
        parts.append(f"{group} '{reason}'" if count >= n else f"{count} of them '{reason}'")
    tracks = set(f.skipped_tracks)
    if len(tracks) == 1 and len(f.skipped_tracks) == n:
        parts.append(f"{group} {tracks.pop()}")
        return ", ".join(parts) + " — that's the track you're dodging."
    return ", ".join(parts) + "."


def _no_exclamation(text: str) -> str | None:
    return "exclamation mark" if "!" in text else None


def _skip_reason(value: object, fallback: SkipReason | None) -> SkipReason:
    if isinstance(value, SkipReason):
        return value
    if isinstance(value, str):
        try:
            return SkipReason(value)
        except ValueError:
            pass
    return fallback or SkipReason.OTHER


# --- the agent -----------------------------------------------------------------


class CoachAgent(Agent):
    name = AgentName.COACH
    prompt_version = "v2"

    def __init__(self) -> None:
        self.prompt = load_prompt(self.name.value, self.prompt_version)

    def run(self, ctx: AgentContext, session: Session, provider: LLMProvider) -> ProposalDraft:
        if ctx.block_id is not None:
            return self.next_action(ctx, session, provider)
        return self.observation(ctx, session, provider)

    # --- next_action ---------------------------------------------------------
    def next_action(
        self, ctx: AgentContext, session: Session, provider: LLMProvider
    ) -> ProposalDraft:
        day = ctx.day_key or today_key()
        plan = PlannerService(session).get_plan(day)
        block = next((b for b in plan.blocks if b.id == ctx.block_id), None) if plan else None
        if block is None:
            raise AgentInputError(f"block {ctx.block_id} not found in the plan for {day}")
        reason = _skip_reason(ctx.extra.get("reason"), block.skip_reason)
        raw_note = ctx.extra.get("note", block.skip_note)
        note = raw_note if isinstance(raw_note, str) and raw_note.strip() else None
        track_name = _track_name(session, block.track_key, {})
        rule_text = rule_next_action(reason, block.action, track_name)
        facts: dict[str, Any] = {
            "action": block.action,
            "track": track_name,
            "reason": reason.value,
            "note": note,
            "planned_minutes": block.planned_minutes,
            "place": block.place,
        }
        llm = ask_for_text(
            provider,
            self.prompt,
            max_chars=NEXT_ACTION_MAX_CHARS,
            task="next_action",
            facts=json.dumps(facts, indent=2),
        )
        text = llm.text if llm.text is not None else rule_text
        return ProposalDraft(
            kind=ProposalKind.NEXT_ACTION,
            title=f"2-minute version — {track_name}",
            summary=text,
            payload={
                "block_id": block.id,
                "text": text,
                "minutes": NEXT_ACTION_MINUTES,
                "start_now": False,
                "source": llm.source,
            },
            inputs_summary={
                "mode": "next_action",
                "day_key": day,
                "block_id": block.id,
                "track_key": block.track_key,
                "action": block.action,
                "reason": reason.value,
                "note": note,
                "rule_text": rule_text,
            },
            output_raw=llm.raw,
            error=llm.error,
        )

    # --- observation ---------------------------------------------------------
    def observation(
        self, ctx: AgentContext, session: Session, provider: LLMProvider
    ) -> ProposalDraft:
        day = ctx.day_key or today_key()
        facts = self.gather_facts(session, day)
        rule_text = rule_observation(facts)
        llm = ask_for_text(
            provider,
            self.prompt,
            max_chars=OBSERVATION_MAX_CHARS,
            check=_no_exclamation,
            task="observation",
            facts=facts.model_dump_json(indent=2),
        )
        text = llm.text if llm.text is not None else rule_text
        return ProposalDraft(
            kind=ProposalKind.OBSERVATION,
            title=f"Observation — {day}",
            summary=text,
            payload={"text": text, "facts": facts.model_dump(mode="json"), "source": llm.source},
            inputs_summary={"mode": "observation", "day_key": day, "rule_text": rule_text},
            output_raw=llm.raw,
            error=llm.error,
        )

    @staticmethod
    def gather_facts(session: Session, day: DayKey) -> ObservationFacts:
        summary = SessionsService(session).today_summary(day)
        planner = PlannerService(session)
        stats = planner.completion_stats(day, day)
        plan = planner.get_plan(day)
        names: dict[TrackKey, str] = {}
        skipped_tracks = [
            _track_name(session, b.track_key, names)
            for b in (plan.blocks if plan else [])
            if b.status == BlockStatus.SKIPPED
        ]
        practice = PracticeService(session).today(day)
        checked, total = HabitsService(session).checked_count(day)
        review = ReviewService(session).day_review(day)
        return ObservationFacts(
            day_key=day,
            focus_minutes=summary.focus_minutes,
            target_minutes=summary.target_minutes,
            sessions=summary.sessions,
            distractions=summary.distractions,
            avg_focus_rating=summary.avg_focus_rating,
            blocks_planned=stats.planned,
            blocks_done=stats.done,
            blocks_partial=stats.partial,
            blocks_skipped=stats.skipped,
            top_skip_reasons=[(str(reason), count) for reason, count in stats.top_skip_reasons],
            skipped_tracks=skipped_tracks,
            questions_total=practice.total,
            questions_by_kind={str(kind): count for kind, count in practice.by_kind.items()},
            habits_checked=checked,
            habits_total=total,
            day_rating=review.rating,
            lesson=review.lesson,
        )


def _track_name(session: Session, track_key: TrackKey | None, cache: dict[TrackKey, str]) -> str:
    """Display name of a block's track; trackless kinds (break, meal, …) read as "no track"."""
    if track_key is None:
        return "no track"
    if track_key not in cache:
        try:
            cache[track_key] = TracksService(session).get_track(track_key).name
        except TrackNotFoundError:
            cache[track_key] = track_key
    return cache[track_key]
