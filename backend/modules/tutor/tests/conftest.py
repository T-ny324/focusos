"""Tutor fixtures. Shared ones (`client`, `db`, clean bus) live in backend/conftest.py."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from backend.core.types import PresetKind
from backend.modules.tracks.schemas import TrackCreate as PriorityTrackCreate
from backend.modules.tracks.service import TracksService
from backend.modules.tutor import service as tutor_service
from backend.modules.tutor.schemas import TrackCreate
from backend.modules.tutor.service import TutorService

NOW = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)
TODAY = "2026-11-05"
# (track name, plan_track_key): the old areas Prob / Stats / Fin / Code as learning tracks
TRACKS: list[tuple[str, str | None]] = [
    ("Probability", "probability"),
    ("Statistics", None),
    ("Finance", "brainteasers"),
    ("Code", "leetcode"),
]
PLAN_KEYS = ("probability", "brainteasers", "leetcode", "ml_pipelines")
TOPICS = [
    ("Probability", "Conditional probability"),
    ("Probability", "Expectation"),
    ("Statistics", "Regression"),
    ("Finance", "Options"),
    ("Code", "Dynamic programming"),
]

Freeze = Callable[[datetime], None]


@pytest.fixture
def freeze(monkeypatch: pytest.MonkeyPatch) -> Freeze:
    def _freeze(when: datetime) -> None:
        monkeypatch.setattr(tutor_service, "now_utc", lambda: when)

    _freeze(NOW)
    return _freeze


def make_plan_tracks(db: Session) -> None:
    """The priority tracks (`tracks` module) a learning track's `plan_track_key` must name."""
    tracks = TracksService(db)
    have = {t.key for t in tracks.list_tracks(include_inactive=True)}
    for key in PLAN_KEYS:
        if key in have:
            continue
        tracks.create_track(
            PriorityTrackCreate(key=key, name=key, tier=1, default_preset=PresetKind.POMODORO)
        )


def make_tracks(db: Session) -> TutorService:
    """The four test learning tracks (no topics)."""
    make_plan_tracks(db)
    s = TutorService(db)
    for name, key in TRACKS:
        s.add_track(TrackCreate(name=name, plan_track_key=key))
    return s


@pytest.fixture
def svc(db: Session, freeze: Freeze) -> TutorService:
    s = make_tracks(db)
    for track, name in TOPICS:
        s.add_topic(track, name)
    return s
