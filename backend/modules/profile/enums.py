"""Enums owned by the profile module's stats radar (stored as their string values)."""

from __future__ import annotations

from enum import StrEnum


class StatSourceKind(StrEnum):
    TUTOR_TRACK = "tutor_track"  # tutor mastery levels (0–4) over a learning track's topics
    TRACK_PRACTICE = "track_practice"  # practice accuracy on a track (via its question kind)
    TRACK_PROGRESS = "track_progress"  # curriculum-item progress on a track
    SELF_RATING = "self_rating"  # a hand-set 0–100 score


class SnapshotTrigger(StrEnum):
    MANUAL = "manual"
    WEEKLY = "weekly"
    TUTOR_SESSION = "tutor_session"
