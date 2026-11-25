"""Tutor vocabulary. Values are exactly as the MCP tutor sends them."""

from __future__ import annotations

from enum import StrEnum


class TrackStatus(StrEnum):
    """A learning track is either worked on (counts towards progress) or archived (kept with its
    history and frozen levels, excluded from progress, due items, day plans and new snapshots)."""

    ACTIVE = "active"
    ARCHIVED = "archived"


class TutorResult(StrEnum):
    CORRECT = "correct"
    RIGHT_IDEA_FLAWED = "right_idea_flawed"
    WRONG = "wrong"
    CORRECT_TOO_SLOW = "correct_too_slow"


class TutorErrorTag(StrEnum):
    SETUP = "SETUP"
    CONDITIONING = "CONDITIONING"
    OVERCOUNT = "OVERCOUNT"
    ALGEBRA = "ALGEBRA"
    APPROX = "APPROX"
    PATTERN_MISS = "PATTERN-MISS"
    DP_STATE = "DP-STATE"
    EDGE = "EDGE"
    COMPLEXITY = "COMPLEXITY"
    SPEED = "SPEED"
    COMMS = "COMMS"


class TutorSessionMode(StrEnum):
    DRILL_PROB = "drill_prob"
    DRILL_CODE = "drill_code"
    DRILL_MIX = "drill_mix"
    LEARN = "learn"
    MOCK = "mock"
    REVIEW = "review"
    EXPLAIN = "explain"
    DIAGNOSTIC = "diagnostic"


MASTERY_LABELS: dict[int, str] = {
    0: "Unseen",
    1: "Exposed",
    2: "Assisted",
    3: "Independent",
    4: "Interview-ready",
}
MAX_LEVEL = 4
MAX_HINT_RUNG = 4
DEFAULT_TARGET_LEVEL = 4
DEFAULT_TRACK_WEIGHT = 1.0
