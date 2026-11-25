"""Stats snapshots freeze the active learning tracks' progress; `tutor_track` sources score an
active track's topics and treat an archived track as no data; per-track history."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from backend.core.types import PresetKind
from backend.modules.profile import schemas
from backend.modules.profile.enums import SnapshotTrigger, StatSourceKind
from backend.modules.profile.service import ProfileService, TrackHistoryNotFoundError
from backend.modules.tracks.schemas import TrackCreate as PriorityTrackCreate
from backend.modules.tracks.service import TracksService
from backend.modules.tutor import schemas as tutor_schemas
from backend.modules.tutor.service import TutorService

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


@pytest.fixture
def world(db: Session, monkeypatch: pytest.MonkeyPatch) -> tuple[ProfileService, TutorService]:
    monkeypatch.setattr("backend.modules.profile.service.now_utc", lambda: NOW)
    monkeypatch.setattr("backend.modules.profile.service.today_key", lambda: "2026-11-25")
    TracksService(db).create_track(
        PriorityTrackCreate(
            key="leetcode", name="LeetCode", tier=1, default_preset=PresetKind.POMODORO
        )
    )
    tutor = TutorService(db)
    tutor.add_track(tutor_schemas.TrackCreate(name="Code", plan_track_key="leetcode"))
    tutor.add_track(tutor_schemas.TrackCreate(name="ML", weight=3.0))
    tutor.add_track(tutor_schemas.TrackCreate(name="Empty"))
    for name in ("Hashing", "Heap"):
        tutor.add_topic("code", name)
    tutor.add_topic("ml", "CNN")
    tutor.update_mastery("Hashing", 4)
    tutor.update_mastery("Heap", 2)
    tutor.update_mastery("CNN", 1)
    profile = ProfileService(db)
    for i, (key, ref) in enumerate((("dsa", "code"), ("ml", "ml"), ("gone", "empty"))):
        profile.create_attribute(
            schemas.StatAttributeCreate(
                key=key,
                name=key.upper(),
                sort_order=i,
                sources=[schemas.StatSourceIn(kind=StatSourceKind.TUTOR_TRACK, ref=ref)],
            )
        )
    return profile, tutor


def test_tutor_track_sources_score_seen_topics_and_archived_tracks_are_no_data(
    world: tuple[ProfileService, TutorService],
) -> None:
    profile, tutor = world
    axes = {a.attribute_key: a for a in profile.skill_radar()}
    assert axes["dsa"].score == 75.0 and "code: 2/2 topics seen" in axes["dsa"].basis
    assert axes["ml"].score == 25.0
    assert axes["gone"].score is None and axes["gone"].basis == "no data yet"
    assert "empty: no topics seen yet (0 topics)" in axes["gone"].sources[0].basis
    tutor.archive_track("code")
    axes = {a.attribute_key: a for a in profile.skill_radar()}
    assert axes["dsa"].score is None
    assert "code: no topics seen yet (0 topics)" in axes["dsa"].sources[0].basis
    with pytest.raises(ValueError, match="unknown learning track 'nope'"):
        profile.create_attribute(
            schemas.StatAttributeCreate(
                key="bad",
                name="Bad",
                sources=[schemas.StatSourceIn(kind=StatSourceKind.TUTOR_TRACK, ref="nope")],
            )
        )
    # Archived tracks are still valid refs (they just score as no data until restored).
    created = profile.create_attribute(
        schemas.StatAttributeCreate(
            key="old",
            name="Old",
            sources=[schemas.StatSourceIn(kind=StatSourceKind.TUTOR_TRACK, ref="Code")],
        )
    )
    assert created.sources[0].ref == "code"


def test_snapshots_freeze_active_tracks_and_the_overall_figure(
    world: tuple[ProfileService, TutorService],
) -> None:
    profile, tutor = world
    tutor.archive_track("ml")
    snap = profile.take_snapshot(SnapshotTrigger.MANUAL, label="day 1")
    assert snap.overall_progress == 75.0  # code only: ml is archived, empty has no topics
    assert [t.track_slug for t in snap.tracks] == ["code", "empty"]
    code = snap.tracks[0]
    assert (code.progress, code.mean_level, code.topics, code.topics_seen) == (75.0, 3.0, 2, 2)
    assert snap.tracks[1].progress is None
    summary = profile.list_snapshots()[0]
    assert summary.overall_progress == 75.0 and summary.track_count == 2

    tutor.restore_track("ml")
    tutor.update_mastery("Hashing", 1)  # levels move; the first snapshot must not
    later = profile.take_snapshot(SnapshotTrigger.MANUAL, label="day 2")
    assert [t.track_slug for t in later.tracks] == ["code", "ml", "empty"]
    assert later.overall_progress == 28.1  # (37.5 * 1 + 25.0 * 3) / 4, rounded to 1 dp
    first = profile.get_snapshot(snap.id)
    assert first.overall_progress == 75.0 and first.tracks[0].progress == 75.0

    hist = profile.track_history("code")
    assert [p.progress for p in hist.points] == [75.0, 37.5]
    assert [p.label for p in hist.points] == ["day 1", "day 2"]
    assert hist.current is not None and hist.current.progress == 37.5
    ml = profile.track_history("ml")
    assert [p.progress for p in ml.points] == [25.0] and ml.name == "ML"
    with pytest.raises(TrackHistoryNotFoundError):
        profile.track_history("nope")
