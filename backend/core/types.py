"""Shared enums and type aliases used across module contracts."""

from __future__ import annotations

from enum import IntEnum, StrEnum

TrackKey = str


class Tier(IntEnum):
    T1 = 1  # job-search grind
    T2 = 2  # deep skills
    T3 = 3  # brain gym


class PresetKind(StrEnum):
    POMODORO = "pomodoro"  # 25/5
    DEEPWORK = "deepwork"  # 50/10
    FREE = "free"


class SessionState(StrEnum):
    RUNNING = "running"
    PAUSED = "paused"
    FINISHED = "finished"


class SessionOutcome(StrEnum):
    DONE = "done"
    PARTIAL = "partial"
    ABANDONED = "abandoned"


class HabitCadence(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"


class QuestionKind(StrEnum):
    PROBABILITY = "probability"
    BRAINTEASER = "brainteaser"
    LEETCODE = "leetcode"


class QuestionOutcome(StrEnum):
    SOLVED = "solved"
    FAILED = "failed"
    HINT = "hint"


class ReviewResult(StrEnum):
    AGAIN = "again"
    HARD = "hard"
    GOOD = "good"
    EASY = "easy"


class SkipReason(StrEnum):
    TIRED = "tired"
    AVOIDED = "avoided"
    UNCLEAR = "unclear"
    INTERRUPTED = "interrupted"
    OTHER = "other"


class BlockKind(StrEnum):
    FOCUS = "focus"  # study / deep work (the spec's "study")
    REVIEW = "review"  # spaced-repetition reviews
    HABIT = "habit"
    ADMIN = "admin"  # applications, email, "log & wrap"
    BREAK = "break"
    MEAL = "meal"
    UNAVAILABLE = "unavailable"  # out, travelling, lectures: nothing can be scheduled here
    PROJECT = "project"
    STOP = "stop"  # a marker block ("HARD STOP"); nothing is done in it


WORK_BLOCK_KINDS: frozenset[BlockKind] = frozenset(
    {BlockKind.FOCUS, BlockKind.REVIEW, BlockKind.HABIT, BlockKind.ADMIN, BlockKind.PROJECT}
)
"""Kinds that need a track and can start a focus session. The rest (break, meal, unavailable,
stop) have no track, are never the "next block", and are never carried over."""


class BlockStatus(StrEnum):
    PLANNED = "planned"
    ACTIVE = "active"  # in progress: a focus or tutor session is running on it
    DONE = "done"
    PARTIAL = "partial"
    SKIPPED = "skipped"
    MOVED = "moved"  # carried over to another day; `moved_to_block_id` points at the copy


class PlanStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    CLOSED = "closed"


class PlanSource(StrEnum):
    MANUAL = "manual"  # edited in the app
    RULE = "rule"
    AGENT = "agent"
    CHAT = "chat"  # written by a Claude chat through the MCP `set_day_plan` tool
    CARRYOVER = "carryover"  # created by moving/carrying over blocks from another day


class CurriculumItemKind(StrEnum):
    MILESTONE = "milestone"
    MODULE = "module"  # e.g. a TradingInterview course module
    LESSON = "lesson"
    RESOURCE = "resource"


class ItemStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class ProjectStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    DONE = "done"


class ApplicationStage(StrEnum):
    RESEARCHING = "researching"
    TO_APPLY = "to_apply"
    APPLIED = "applied"
    ONLINE_TEST = "online_test"
    INTERVIEW = "interview"
    FINAL = "final"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class RoleType(StrEnum):
    QUANT_TRADER = "quant_trader"
    QUANT_RESEARCHER = "quant_researcher"
    DSP = "dsp"
    FPGA = "fpga"
    AI_ML = "ai_ml"
    OTHER = "other"


class CubePenalty(StrEnum):
    NONE = "none"
    PLUS2 = "+2"
    DNF = "dnf"


class ChessEntryKind(StrEnum):
    GAME = "game"
    PUZZLES = "puzzles"
    STUDY = "study"


class AgentName(StrEnum):
    PLANNER = "planner"
    COACH = "coach"
    REVIEW = "review"
    PROFILER = "profiler"
    CURRICULUM = "curriculum"


class ProposalKind(StrEnum):
    PLAN = "plan"
    NEXT_ACTION = "next_action"
    OBSERVATION = "observation"
    WEEKLY_REVIEW = "weekly_review"
    TARGETS = "targets"
    OPERATING_MANUAL = "operating_manual"
    CURRICULUM = "curriculum"


class ProposalStatus(StrEnum):
    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    APPLIED = "applied"
    FAILED = "failed"
