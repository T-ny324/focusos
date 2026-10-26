"""CoachAgent: rule-based texts for every skip reason and observation rule, both full paths,
LLM enrichment with valid/invalid replies."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy.orm import Session

from backend.core.clock import today_key
from backend.core.types import (
    BlockStatus,
    ProposalKind,
    QuestionKind,
    QuestionOutcome,
    SkipReason,
)
from backend.modules.agents import schemas
from backend.modules.agents.agents.base import TEXT_SCHEMA, AgentInputError, parse_text_json
from backend.modules.agents.agents.coach import (
    CoachAgent,
    ObservationFacts,
    rule_next_action,
    rule_observation,
)
from backend.modules.agents.providers import NoneProvider, ProviderError
from backend.modules.agents.tests.conftest import (
    ACTION,
    DAY,
    FakePlanner,
    FakeProvider,
    make_block,
    make_plan,
    make_stats,
)
from backend.modules.habits.schemas import HabitCreate
from backend.modules.habits.service import HabitsService
from backend.modules.practice.schemas import QuestionCreate
from backend.modules.practice.service import PracticeService
from backend.modules.tracks.schemas import TrackCreate
from backend.modules.tracks.service import TracksService

NONE = NoneProvider()
FPGA = "FPGA self-study"


def ctx(**kw: Any) -> schemas.AgentContext:
    return schemas.AgentContext(day_key=DAY, **kw)


# --- rule texts ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        (
            SkipReason.TIRED,
            f"Open {FPGA} and do only the first 2 minutes of: {ACTION}. "
            "Stop when the 5-minute timer ends.",
        ),
        (
            SkipReason.AVOIDED,
            f"The 2-minute version: open the material for '{ACTION}' and write one sentence "
            "saying what the very first step is.",
        ),
        (
            SkipReason.UNCLEAR,
            f"Write one line describing what 'done' looks like for: {ACTION}. "
            "Then do a 5-minute timer on that line.",
        ),
        (
            SkipReason.INTERRUPTED,
            f"Restart with the smallest piece of: {ACTION} — the first item only.",
        ),
        (SkipReason.OTHER, f"Do the first 2 minutes of: {ACTION}."),
    ],
)
def test_rule_next_action_by_reason(reason: SkipReason, expected: str) -> None:
    assert rule_next_action(reason, ACTION, FPGA) == expected


def facts(**overrides: Any) -> ObservationFacts:
    base: dict[str, Any] = {
        "day_key": DAY,
        "focus_minutes": 310,
        "target_minutes": 300,
        "sessions": 5,
        "distractions": 1,
        "blocks_planned": 5,
        "blocks_done": 5,
        "questions_total": 12,
        "habits_checked": 5,
        "habits_total": 5,
    }
    base.update(overrides)
    return ObservationFacts(**base)


def test_observation_rule_1_skips_name_count_reason_and_shared_track() -> None:
    f = facts(
        blocks_skipped=2,
        blocks_done=3,
        top_skip_reasons=[("avoided", 2)],
        skipped_tracks=["FPGA", "FPGA"],
    )
    assert rule_observation(f) == (
        "You skipped 2 of 5 blocks, both 'avoided', both FPGA — that's the track you're dodging."
    )
    f = facts(
        blocks_skipped=3,
        blocks_done=2,
        top_skip_reasons=[("tired", 2), ("other", 1)],
        skipped_tracks=["FPGA", "LeetCode", "FPGA"],
    )
    assert rule_observation(f) == "You skipped 3 of 5 blocks, 2 of them 'tired'."
    f = facts(blocks_skipped=3, top_skip_reasons=[("tired", 3)], skipped_tracks=["Quantum"] * 3)
    assert rule_observation(f) == (
        "You skipped 3 of 5 blocks, all 'tired', all Quantum — that's the track you're dodging."
    )
    assert rule_observation(facts(blocks_skipped=2)) == "You skipped 2 of 5 blocks."
    # skips outrank a bad focus number, no questions and distractions
    f = facts(blocks_skipped=2, focus_minutes=10, questions_total=0, distractions=9)
    assert rule_observation(f).startswith("You skipped 2 of 5 blocks")


def test_observation_rule_2_focus_below_half_of_target() -> None:
    f = facts(focus_minutes=95, questions_total=4, habits_checked=3)
    assert rule_observation(f) == "Focus 95 of 300 min; 4 questions logged; 3/5 habits."
    assert rule_observation(facts(focus_minutes=149)).startswith("Focus 149 of 300 min")
    assert not rule_observation(facts(focus_minutes=150)).startswith("Focus")
    # a single skip is not rule 1
    assert rule_observation(facts(blocks_skipped=1, focus_minutes=100)).startswith("Focus 100")
    # rule 2 outranks no-questions and distractions
    f = facts(focus_minutes=0, questions_total=0, distractions=9)
    assert rule_observation(f) == "Focus 0 of 300 min; 0 questions logged; 5/5 habits."


def test_observation_rule_3_no_questions() -> None:
    expected = "No questions logged today; Tier 1 did not happen."
    assert rule_observation(facts(questions_total=0)) == expected
    assert rule_observation(facts(questions_total=0, distractions=9)) == expected


def test_observation_rule_4_distractions() -> None:
    assert rule_observation(facts(distractions=5, sessions=4)) == (
        "5 distractions across 4 sessions — your environment, not your willpower."
    )
    assert not rule_observation(facts(distractions=4)).endswith("willpower.")


def test_observation_rule_5_plain_summary() -> None:
    assert rule_observation(facts()) == "5/5 blocks, 310 focus min, 12 questions, 5/5 habits."
    f = facts(blocks_planned=0, blocks_done=0, focus_minutes=160)
    assert rule_observation(f) == "No plan, 160 focus min, 12 questions, 5/5 habits."
    f = facts(target_minutes=0, focus_minutes=0, blocks_done=4)
    assert rule_observation(f) == "4/5 blocks, 0 focus min, 12 questions, 5/5 habits."


def test_parse_text_json_tolerates_fences_and_prose() -> None:
    assert parse_text_json('```json\n{"text": "Go."}\n```') == "Go."
    assert parse_text_json('Sure: {"text": "Go now."} ok') == "Go now."
    assert parse_text_json('  {"text": "x", "extra": 1}  ') == "x"
    for bad in ("", "{", "[1]", '{"text": 3}', '{"answer": "x"}', 'x {"text": } y'):
        with pytest.raises(ValueError, match=r"JSON|text"):
            parse_text_json(bad)


# --- next_action path ------------------------------------------------------------


@pytest.fixture
def skipped_plan(fake_planner: type[FakePlanner]) -> type[FakePlanner]:
    fake_planner.plan = make_plan(
        [
            make_block(
                7,
                status=BlockStatus.SKIPPED,
                skip_reason=SkipReason.AVOIDED,
                skip_note="dreading it",
            ),
            make_block(8, order=1, track_key="leetcode", action="2 mediums"),
        ]
    )
    return fake_planner


def test_next_action_rule_path_uses_context_reason_and_track_name(
    db: Session, skipped_plan: type[FakePlanner]
) -> None:
    TracksService(db).create_track(TrackCreate(key="fpga", name=FPGA, tier=2))
    draft = CoachAgent().run(ctx(block_id=7, extra={"reason": "tired", "note": "late"}), db, NONE)
    assert draft.kind is ProposalKind.NEXT_ACTION
    assert draft.title == f"2-minute version — {FPGA}"
    assert draft.payload == {
        "block_id": 7,
        "text": rule_next_action(SkipReason.TIRED, ACTION, FPGA),
        "minutes": 5,
        "start_now": False,
        "source": "rule",
    }
    assert draft.summary == draft.payload["text"]
    assert draft.inputs_summary == {
        "mode": "next_action",
        "day_key": DAY,
        "block_id": 7,
        "track_key": "fpga",
        "action": ACTION,
        "reason": "tired",
        "note": "late",
        "rule_text": draft.payload["text"],
    }
    assert draft.output_raw is None and draft.error is None


def test_next_action_reason_falls_back_to_block_then_other(
    db: Session, skipped_plan: type[FakePlanner]
) -> None:
    draft = CoachAgent().run(ctx(block_id=7), db, NONE)  # block 7 was skipped as 'avoided'
    assert draft.inputs_summary["reason"] == "avoided"
    assert draft.inputs_summary["note"] == "dreading it"
    assert draft.payload["text"].startswith("The 2-minute version")
    # unknown reason + block not skipped → other; unknown track key → the key is the name
    draft = CoachAgent().run(ctx(block_id=8, extra={"reason": "bogus", "note": "  "}), db, NONE)
    assert draft.inputs_summary["reason"] == "other" and draft.inputs_summary["note"] is None
    assert draft.payload["text"] == "Do the first 2 minutes of: 2 mediums."
    assert draft.title == "2-minute version — leetcode"


def test_next_action_unknown_block_is_an_input_error(
    db: Session, fake_planner: type[FakePlanner]
) -> None:
    with pytest.raises(AgentInputError, match="block 7"):
        CoachAgent().run(ctx(block_id=7), db, NONE)  # no plan at all
    fake_planner.plan = make_plan([make_block(1)])
    with pytest.raises(AgentInputError, match="block 7"):
        CoachAgent().run(ctx(block_id=7), db, NONE)


def test_next_action_llm_enrichment_with_valid_json(
    db: Session, skipped_plan: type[FakePlanner]
) -> None:
    provider = FakeProvider('{"text": "Open Harris ch.3 and read only the first page."}')
    draft = CoachAgent().run(ctx(block_id=7, extra={"reason": "avoided"}), db, provider)
    assert draft.payload["source"] == "llm"
    assert draft.payload["text"] == "Open Harris ch.3 and read only the first page."
    assert draft.summary == draft.payload["text"] and draft.error is None
    assert draft.output_raw == '{"text": "Open Harris ch.3 and read only the first page."}'
    [messages] = provider.calls
    assert messages[0].role == "system" and messages[1].role == "user"
    assert "Task: next_action" in messages[1].content
    facts_json = messages[1].content.split("Facts (JSON):\n", 1)[1].rsplit("\n\nReply", 1)[0]
    sent = json.loads(facts_json)
    assert sent == {
        "action": ACTION,
        "track": "fpga",
        "reason": "avoided",
        "note": "dreading it",
        "planned_minutes": 50,
        "place": "desk",
    }
    assert provider.json_schemas == [TEXT_SCHEMA]


@pytest.mark.parametrize(
    ("reply", "error_part"),
    [
        ("not json at all", "invalid reply"),
        ('{"answer": "x"}', "invalid reply"),
        ('{"text": "   "}', "empty text"),
        ('{"text": "' + "x" * 201 + '"}', "too long (201 > 200)"),
        (ProviderError("ollama: HTTP 500 from /api/chat"), "HTTP 500"),
        (NotImplementedError("anthropic provider: M4"), "M4"),
    ],
)
def test_next_action_llm_failures_fall_back_and_record_error(
    db: Session, skipped_plan: type[FakePlanner], reply: str | Exception, error_part: str
) -> None:
    draft = CoachAgent().run(ctx(block_id=7), db, FakeProvider(reply))
    assert draft.payload["source"] == "rule"
    assert draft.payload["text"] == rule_next_action(SkipReason.AVOIDED, ACTION, "fpga")
    assert draft.error is not None and error_part in draft.error
    assert draft.output_raw == (reply if isinstance(reply, str) else None)


def test_llm_unavailable_is_recorded_but_never_called(
    db: Session, skipped_plan: type[FakePlanner]
) -> None:
    provider = FakeProvider('{"text": "never"}', available=False)
    draft = CoachAgent().run(ctx(block_id=7), db, provider)
    assert draft.payload["source"] == "rule"
    assert draft.error == "fake unavailable: fake is down" and provider.calls == []


# --- observation path -------------------------------------------------------------


def test_observation_rule_path_reads_every_source(
    db: Session, fake_planner: type[FakePlanner]
) -> None:
    today = today_key()
    fake_planner.stats = make_stats(
        today, planned=5, done=3, skipped=2, top_skip_reasons=[(SkipReason.AVOIDED, 2)]
    )
    fake_planner.plan = make_plan(
        [
            make_block(1, status=BlockStatus.SKIPPED, skip_reason=SkipReason.AVOIDED),
            make_block(2, status=BlockStatus.SKIPPED, skip_reason=SkipReason.AVOIDED),
            make_block(3, track_key="leetcode", status=BlockStatus.DONE),
        ],
        day_key=today,
    )
    TracksService(db).create_track(TrackCreate(key="fpga", name=FPGA, tier=2))
    practice = PracticeService(db)
    for _ in range(3):
        practice.log_question(
            QuestionCreate(
                kind=QuestionKind.PROBABILITY, source="Green book", outcome=QuestionOutcome.SOLVED
            )
        )
    habits = HabitsService(db)
    first = habits.create(HabitCreate(name="Up by 08:00"))
    habits.create(HabitCreate(name="Walk"))
    habits.check(first.id, today)

    draft = CoachAgent().run(schemas.AgentContext(day_key=today), db, NONE)
    assert draft.kind is ProposalKind.OBSERVATION and draft.title == f"Observation — {today}"
    assert draft.payload["source"] == "rule"
    assert draft.payload["text"] == (
        f"You skipped 2 of 5 blocks, both 'avoided', both {FPGA} — that's the track you're dodging."
    )
    f = draft.payload["facts"]
    assert f["day_key"] == today
    assert f["questions_total"] == 3 and f["questions_by_kind"]["probability"] == 3
    assert f["questions_by_kind"]["leetcode"] == 0
    assert (f["habits_checked"], f["habits_total"]) == (1, 2)
    assert (f["focus_minutes"], f["target_minutes"], f["sessions"]) == (0, 300, 0)
    assert f["skipped_tracks"] == [FPGA, FPGA] and f["top_skip_reasons"] == [["avoided", 2]]
    assert (f["blocks_planned"], f["blocks_done"], f["blocks_skipped"]) == (5, 3, 2)
    assert f["day_rating"] is None and f["lesson"] is None
    assert draft.inputs_summary == {
        "mode": "observation",
        "day_key": today,
        "rule_text": draft.payload["text"],
    }
    assert draft.output_raw is None and draft.error is None


def test_observation_defaults_to_today_on_an_empty_day(
    db: Session, fake_planner: type[FakePlanner]
) -> None:
    draft = CoachAgent().run(schemas.AgentContext(), db, NONE)
    assert draft.payload["facts"]["day_key"] == today_key()
    assert draft.payload["text"] == "Focus 0 of 300 min; 0 questions logged; 0/0 habits."


def test_observation_llm_enrichment_and_validation(
    db: Session, fake_planner: type[FakePlanner]
) -> None:
    provider = FakeProvider('{"text": "Zero questions; Tier 1 did not happen today."}')
    draft = CoachAgent().run(ctx(), db, provider)
    assert draft.payload["source"] == "llm"
    assert draft.payload["text"] == "Zero questions; Tier 1 did not happen today."
    [messages] = provider.calls
    assert "Task: observation" in messages[1].content
    assert '"questions_total": 0' in messages[1].content

    draft = CoachAgent().run(ctx(), db, FakeProvider('{"text": "Great day!"}'))
    assert draft.payload["source"] == "rule"
    assert draft.error is not None and "exclamation" in draft.error
    assert draft.payload["text"] == "Focus 0 of 300 min; 0 questions logged; 0/0 habits."
    assert draft.output_raw == '{"text": "Great day!"}'
