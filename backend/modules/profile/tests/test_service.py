from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy.orm import Session

from backend.core.clock import now_utc as real_now
from backend.core.prefs import PrefsService
from backend.core.types import QuestionKind, QuestionOutcome
from backend.modules.practice.schemas import QuestionCreate
from backend.modules.practice.service import PracticeService
from backend.modules.profile import schemas
from backend.modules.profile.enums import SnapshotTrigger, StatSourceKind
from backend.modules.profile.service import (
    AttributeExistsError,
    AttributeLimitError,
    AttributeNotFoundError,
    ProfileService,
    SnapshotNotFoundError,
    seed,
)
from backend.modules.profile.tests.conftest import FakeClock, self_source
from backend.modules.tracks.schemas import CurriculumItemCreate, CurriculumProgress, TrackCreate
from backend.modules.tracks.service import TracksService
from backend.modules.tutor.enums import TutorResult, TutorSessionMode
from backend.modules.tutor.schemas import AttemptCreate
from backend.modules.tutor.schemas import TrackCreate as TutorTrackCreate
from backend.modules.tutor.service import TutorService

Maker = Callable[..., list[schemas.StatAttributeOut]]


def attr(key: str, *sources: schemas.StatSourceIn, **kw: Any) -> schemas.StatAttributeCreate:
    return schemas.StatAttributeCreate(
        key=key, name=kw.pop("name", key.title()), sources=list(sources), **kw
    )


def src(kind: StatSourceKind, ref: str | None = None, **kw: Any) -> schemas.StatSourceIn:
    return schemas.StatSourceIn(kind=kind, ref=ref, **kw)


def make_track(db: Session, name: str = "Probability") -> TutorService:
    tutor = TutorService(db)
    tutor.add_track(TutorTrackCreate(name=name))
    return tutor


def log_attempts(db: Session, track: str, topic: str, n: int) -> None:
    tutor = TutorService(db)
    tutor.start_session(TutorSessionMode.DRILL_MIX, "test")
    for i in range(n):
        tutor.log_attempt(
            AttemptCreate(
                track=track,
                topic=topic,
                item=f"q{i}",
                result=TutorResult.CORRECT,
                target_seconds=60,
            )
        )
    tutor.end_session(None)


# --- radar with real sibling data ------------------------------------------------------


def test_radar_tutor_track_from_mastery(db: Session) -> None:
    tutor = make_track(db)
    tutor.add_topic("Probability", "Bayes")
    tutor.add_topic("Probability", "Combinatorics")
    tutor.add_topic("Probability", "Untouched")
    tutor.update_mastery("Bayes", 4)
    tutor.update_mastery("Combinatorics", 2)
    log_attempts(db, "Probability", "Bayes", 4)
    svc = ProfileService(db)
    svc.create_attribute(attr("prob", src(StatSourceKind.TUTOR_TRACK, "Probability")))
    (axis,) = svc.skill_radar()
    assert axis.score == 75.0
    assert axis.confidence == 0.1  # 4 attempts / 40
    assert axis.basis == "probability: 2/3 topics seen, mean 3.0/4; 4 attempts"
    assert svc.get_attribute("prob").sources[0].ref == "probability"  # canonical slug


def test_radar_track_practice_window_and_outcomes(db: Session, clock: FakeClock) -> None:
    practice = PracticeService(db)
    # real "now" for logging; the fake clock is for the profile service and sits near real time
    clock.now = real_now()
    for outcome in (QuestionOutcome.SOLVED, QuestionOutcome.SOLVED, QuestionOutcome.HINT):
        practice.log_question(
            QuestionCreate(kind=QuestionKind.PROBABILITY, source="x", outcome=outcome)
        )
    practice.log_question(
        QuestionCreate(
            kind=QuestionKind.PROBABILITY,
            source="x",
            outcome=QuestionOutcome.FAILED,
            logged_at=clock.now - timedelta(days=200),
        )
    )
    practice.log_question(
        QuestionCreate(kind=QuestionKind.LEETCODE, source="x", outcome=QuestionOutcome.SOLVED)
    )
    svc = ProfileService(db)
    svc.create_attribute(attr("p", src(StatSourceKind.TRACK_PRACTICE, "probability")))
    svc.create_attribute(
        attr("p30", src(StatSourceKind.TRACK_PRACTICE, "probability", window_days=1))
    )
    svc.create_attribute(attr("lc", src(StatSourceKind.TRACK_PRACTICE, "leetcode")))
    svc.create_attribute(attr("other", src(StatSourceKind.TRACK_PRACTICE, "fpga")))
    axes = {a.attribute_key: a for a in svc.skill_radar()}
    assert axes["p"].score == 66.7
    assert axes["p"].basis == "probability: 2/3 solved in 90 d (67%)"
    assert axes["p30"].score == 66.7
    assert axes["lc"].score == 100.0
    assert axes["other"].score is None and axes["other"].basis == "no data yet"


def test_radar_track_progress_and_unknown_track(db: Session) -> None:
    tracks = TracksService(db)
    tracks.create_track(TrackCreate(key="wifi", name="WiFi"))
    done = tracks.create_item(CurriculumItemCreate(track_key="wifi", title="a"))
    half = tracks.create_item(CurriculumItemCreate(track_key="wifi", title="b"))
    tracks.create_item(CurriculumItemCreate(track_key="wifi", title="c"))
    tracks.set_progress(done.id, CurriculumProgress(progress_pct=100))
    tracks.set_progress(half.id, CurriculumProgress(progress_pct=50))
    svc = ProfileService(db)
    svc.create_attribute(attr("w", src(StatSourceKind.TRACK_PROGRESS, "wifi")))
    svc.create_attribute(attr("ghost", src(StatSourceKind.TRACK_PROGRESS, "nope")))
    axes = {a.attribute_key: a for a in svc.skill_radar()}
    assert axes["w"].score == 50.0
    assert axes["w"].confidence == 0.6
    assert axes["w"].basis == "wifi: 1/3 items done, mean 50%"
    assert axes["ghost"].score is None
    assert axes["ghost"].sources[0].basis == "track 'nope' not found"


def test_radar_weights_fallback_and_no_data(db: Session) -> None:
    svc = ProfileService(db)
    svc.create_attribute(
        attr(
            "mix",
            src(StatSourceKind.SELF_RATING, value=80, weight=3),
            src(StatSourceKind.SELF_RATING, value=40, weight=1),
            src(StatSourceKind.SELF_RATING, value=0, fallback=True),
        )
    )
    svc.create_attribute(attr("fb", src(StatSourceKind.TRACK_PROGRESS, "nope"), self_source(30)))
    svc.create_attribute(
        attr("fb2", src(StatSourceKind.TRACK_PROGRESS, "nope", fallback=False), self_source(None))
    )
    axes = {a.attribute_key: a for a in svc.skill_radar()}
    assert axes["mix"].score == 70.0
    assert [s.used for s in axes["mix"].sources] == [True, True, False]
    assert axes["fb"].score == 30.0
    assert axes["fb2"].score is None
    assert axes["fb2"].confidence == 0 and axes["fb2"].basis == "no data yet"


def test_stats_current_ranking_and_active_only(
    db: Session, make_attrs: Maker, clock: FakeClock
) -> None:
    make_attrs(5)
    svc = ProfileService(db)
    svc.update_attribute("a5", schemas.StatAttributeUpdate(name="A5", active=False))
    radar = svc.stats_current()
    assert [a.attribute_key for a in radar.axes] == ["a1", "a2", "a3", "a4"]
    assert radar.strengths == ["a4", "a3"]
    assert radar.weaknesses == ["a1", "a2"]
    assert radar.day_key == clock.today() and radar.computed_at == clock.now


# --- attributes ---------------------------------------------------------------------------


def test_attribute_crud_and_validation(db: Session, make_attrs: Maker) -> None:
    make_attrs(3)
    svc = ProfileService(db)
    assert [a.key for a in svc.list_attributes()] == ["a1", "a2", "a3"]
    with pytest.raises(AttributeExistsError):
        svc.create_attribute(attr("a1"))
    with pytest.raises(AttributeNotFoundError):
        svc.get_attribute("zz")
    with pytest.raises(ValueError, match="unknown learning track"):
        svc.create_attribute(attr("bad", src(StatSourceKind.TUTOR_TRACK, "Nope")))
    with pytest.raises(ValueError, match="tutor_track needs"):
        svc.create_attribute(attr("bad", src(StatSourceKind.TUTOR_TRACK)))
    for kind in (StatSourceKind.TRACK_PRACTICE, StatSourceKind.TRACK_PROGRESS):
        with pytest.raises(ValueError, match="track key"):
            svc.create_attribute(attr("bad", src(kind, "  ")))
    assert len(svc.list_attributes()) == 3  # nothing half-created


def test_sources_ignore_irrelevant_fields(db: Session) -> None:
    make_track(db, "Code")
    svc = ProfileService(db)
    out = svc.create_attribute(
        attr(
            "x",
            src(StatSourceKind.TRACK_PROGRESS, "t", topic_prefix="ML:", window_days=5, value=9),
            src(StatSourceKind.TUTOR_TRACK, "code", topic_prefix=" ML: ", exclude_prefix=""),
        )
    )
    a, b = out.sources
    assert (a.topic_prefix, a.window_days, a.value) == (None, None, None)
    assert (b.ref, b.topic_prefix, b.exclude_prefix, b.sort_order) == ("code", "ML:", None, 1)


def test_self_rating_value_day(db: Session, make_attrs: Maker, clock: FakeClock) -> None:
    make_attrs(3)
    svc = ProfileService(db)
    assert svc.get_attribute("a1").sources[0].value_day == "2026-11-11"
    clock.advance(days=2)
    same = svc.update_attribute(
        "a1", schemas.StatAttributeUpdate(name="Renamed", sources=[self_source(10)])
    )
    assert same.sources[0].value_day == "2026-11-11"
    changed = svc.update_attribute(
        "a1", schemas.StatAttributeUpdate(name="Renamed", sources=[self_source(55)])
    )
    assert changed.sources[0].value_day == "2026-11-13"
    cleared = svc.update_attribute(
        "a1", schemas.StatAttributeUpdate(name="Renamed", sources=[self_source(None)])
    )
    assert cleared.sources[0].value is None and cleared.sources[0].value_day is None


def test_update_replaces_sources_and_touches_updated_at(
    db: Session, make_attrs: Maker, clock: FakeClock
) -> None:
    make_attrs(3)
    svc = ProfileService(db)
    clock.advance(hours=1)
    out = svc.update_attribute(
        "a2",
        schemas.StatAttributeUpdate(
            name="New", sort_order=9, sources=[src(StatSourceKind.TRACK_PROGRESS, "t")]
        ),
    )
    assert out.name == "New" and out.sort_order == 9
    assert [s.kind for s in out.sources] == [StatSourceKind.TRACK_PROGRESS]
    assert out.updated_at > out.created_at
    with pytest.raises(AttributeNotFoundError):
        svc.update_attribute("zz", schemas.StatAttributeUpdate(name="x"))


def test_active_limits(db: Session, make_attrs: Maker) -> None:
    make_attrs(10)
    svc = ProfileService(db)
    with pytest.raises(AttributeLimitError):
        svc.create_attribute(attr("a11"))
    inactive = svc.create_attribute(attr("a11", active=False))  # inactive is not limited
    assert not inactive.active
    with pytest.raises(AttributeLimitError):
        svc.update_attribute("a11", schemas.StatAttributeUpdate(name="x", active=True))
    for key in ("a1", "a2", "a3", "a4", "a5", "a6", "a7"):
        svc.delete_attribute(key)
    # three active left
    with pytest.raises(AttributeLimitError):
        svc.delete_attribute("a8")
    with pytest.raises(AttributeLimitError):
        svc.update_attribute("a8", schemas.StatAttributeUpdate(name="x", active=False))
    svc.delete_attribute("a11")  # inactive: allowed
    assert [a.key for a in svc.list_attributes()] == ["a8", "a9", "a10"]
    assert [a.key for a in svc.list_attributes(include_inactive=True)] == ["a8", "a9", "a10"]


def test_include_inactive_listing(db: Session, make_attrs: Maker) -> None:
    make_attrs(4)
    svc = ProfileService(db)
    svc.update_attribute("a4", schemas.StatAttributeUpdate(name="x", active=False))
    assert len(svc.list_attributes()) == 3
    assert len(svc.list_attributes(include_inactive=True)) == 4


# --- snapshots -------------------------------------------------------------------------------


def test_snapshot_is_immutable_history(db: Session, make_attrs: Maker, clock: FakeClock) -> None:
    make_attrs(3)
    tutor = make_track(db)
    tutor.add_topic("Probability", "Bayes")
    svc = ProfileService(db)
    svc.create_attribute(
        attr(
            "prob",
            src(StatSourceKind.TUTOR_TRACK, "Probability"),
            name="Probability",
            sort_order=10,
        )
    )
    snap = svc.take_snapshot(label="before", note="n")
    assert snap.trigger == SnapshotTrigger.MANUAL and snap.day_key == "2026-11-11"
    assert [v.attribute_key for v in snap.values] == ["a1", "a2", "a3", "prob"]
    assert snap.values[3].score is None and snap.values[3].basis == "no data yet"

    svc.update_attribute(
        "a1", schemas.StatAttributeUpdate(name="Renamed", sources=[self_source(99)])
    )
    tutor.update_mastery("Bayes", 4)
    log_attempts(db, "Probability", "Bayes", 3)
    again = svc.get_snapshot(snap.id)
    assert again == snap
    assert again.values[0].attribute_name == "Attr 1" and again.values[0].score == 10.0
    assert svc.take_snapshot().values[0].attribute_name == "Renamed"


def test_snapshot_survives_attribute_deletion(db: Session, make_attrs: Maker) -> None:
    make_attrs(4)
    svc = ProfileService(db)
    snap = svc.take_snapshot()
    svc.delete_attribute("a4")
    assert svc.get_snapshot(snap.id) == snap
    with pytest.raises(SnapshotNotFoundError):
        svc.get_snapshot(9999)


def test_auto_snapshot_one_per_day_across_triggers(
    db: Session, make_attrs: Maker, clock: FakeClock
) -> None:
    make_attrs(3)
    svc = ProfileService(db)
    day = clock.today()
    first = svc.auto_snapshot(SnapshotTrigger.TUTOR_SESSION, day)
    assert first is not None and first.day_key == day
    assert svc.auto_snapshot(SnapshotTrigger.WEEKLY, day) is None
    assert svc.auto_snapshot(SnapshotTrigger.TUTOR_SESSION, day) is None
    assert svc.take_snapshot() is not None  # manual always allowed
    assert svc.auto_snapshot(SnapshotTrigger.TUTOR_SESSION, "2026-11-12") is not None
    with pytest.raises(ValueError):
        svc.auto_snapshot(SnapshotTrigger.MANUAL, day)


def test_manual_snapshot_does_not_block_automatic(
    db: Session, make_attrs: Maker, clock: FakeClock
) -> None:
    make_attrs(3)
    svc = ProfileService(db)
    svc.take_snapshot()
    assert svc.auto_snapshot(SnapshotTrigger.WEEKLY, clock.today()) is not None


def test_weekly_once_per_iso_week(db: Session, make_attrs: Maker, clock: FakeClock) -> None:
    make_attrs(3)
    svc = ProfileService(db)
    # 2026-11-11 is a Wednesday; ISO week Mon 11-09 .. Sun 11-15
    assert svc.auto_snapshot(SnapshotTrigger.WEEKLY, "2026-11-11") is not None
    assert svc.auto_snapshot(SnapshotTrigger.WEEKLY, "2026-11-12") is None
    assert svc.auto_snapshot(SnapshotTrigger.WEEKLY, "2026-11-15") is None
    assert svc.auto_snapshot(SnapshotTrigger.WEEKLY, "2026-11-16") is not None  # Monday
    assert svc.auto_snapshot(SnapshotTrigger.WEEKLY, "2026-11-17") is None
    assert svc.auto_snapshot(SnapshotTrigger.WEEKLY, "2026-11-22") is None  # Sunday, same week
    # a tutor snapshot mid-week does not count as the weekly one
    assert svc.auto_snapshot(SnapshotTrigger.TUTOR_SESSION, "2026-11-24") is not None
    assert svc.auto_snapshot(SnapshotTrigger.WEEKLY, "2026-11-25") is not None


def test_tutor_trigger_pref_gate(db: Session, make_attrs: Maker, clock: FakeClock) -> None:
    make_attrs(3)
    svc = ProfileService(db)
    PrefsService(db).set("stats_snapshot_on_tutor_session", False)
    assert svc.auto_snapshot(SnapshotTrigger.TUTOR_SESSION, clock.today()) is None
    assert svc.auto_snapshot(SnapshotTrigger.WEEKLY, clock.today()) is not None  # unaffected
    PrefsService(db).set("stats_snapshot_on_tutor_session", True)
    assert svc.auto_snapshot(SnapshotTrigger.TUTOR_SESSION, "2026-11-12") is not None


def test_tutor_trigger_defaults_on_without_pref(db: Session, make_attrs: Maker) -> None:
    make_attrs(3)
    assert ProfileService(db).auto_snapshot(SnapshotTrigger.TUTOR_SESSION, "2026-11-12")


def test_list_snapshots_order_mean_and_limit(
    db: Session, make_attrs: Maker, clock: FakeClock
) -> None:
    make_attrs(3)
    svc = ProfileService(db)
    svc.create_attribute(attr("nodata", src(StatSourceKind.TRACK_PROGRESS, "nope")))
    first = svc.take_snapshot(label="one")
    clock.advance(days=1)
    second = svc.take_snapshot(label="two")
    rows = svc.list_snapshots()
    assert [r.id for r in rows] == [second.id, first.id]
    assert rows[0].attribute_count == 4
    assert rows[0].mean_score == 20.0  # (10+20+30)/3, the no-data axis is excluded
    assert [r.id for r in svc.list_snapshots(limit=1)] == [second.id]
    empty = ProfileService(db)
    for k in ("a1", "a2", "a3"):
        empty.update_attribute(k, schemas.StatAttributeUpdate(name=k, sources=[self_source(None)]))
    assert empty.take_snapshot().values[0].score is None
    assert svc.list_snapshots()[0].mean_score is None


# --- history ----------------------------------------------------------------------------------


def test_history_order_current_and_deleted(
    db: Session, make_attrs: Maker, clock: FakeClock
) -> None:
    make_attrs(5)
    svc = ProfileService(db)
    s1 = svc.take_snapshot()
    clock.advance(days=1)
    svc.update_attribute("a1", schemas.StatAttributeUpdate(name="Fresh", sources=[self_source(60)]))
    s2 = svc.take_snapshot(label="later")
    h = svc.history("a1")
    assert [p.snapshot_id for p in h.points] == [s1.id, s2.id]
    assert [p.score for p in h.points] == [10.0, 60.0]
    assert h.points[1].label == "later" and h.points[1].trigger == SnapshotTrigger.MANUAL
    assert h.name == "Fresh"
    assert h.current is not None and h.current.score == 60.0

    svc.update_attribute("a2", schemas.StatAttributeUpdate(name="Off", active=False))
    assert svc.history("a2").current is None
    assert len(svc.history("a2").points) == 2

    clock.advance(days=1)
    svc.take_snapshot()
    svc.delete_attribute("a3")
    h3 = svc.history("a3")
    assert h3.name == "Attr 3" and h3.current is None and len(h3.points) == 3
    with pytest.raises(AttributeNotFoundError):
        svc.history("never_existed")


def test_history_attribute_without_snapshots(db: Session, make_attrs: Maker) -> None:
    make_attrs(3)
    h = ProfileService(db).history("a1")
    assert h.points == [] and h.current is not None


# --- seed -------------------------------------------------------------------------------------


SEED: dict[str, Any] = {
    "attributes": [
        {
            "key": "probability",
            "name": "Probability",
            "sources": [{"kind": "tutor_track", "ref": "probability"}],
        },
        {
            "key": "dsa",
            "name": "DSA",
            "sources": [{"kind": "tutor_track", "ref": "code", "exclude_prefix": "ML:"}],
        },
        {"key": "me", "name": "Me", "sources": [{"kind": "self_rating", "fallback": True}]},
    ]
}


def test_seed_is_idempotent_and_never_restores(db: Session) -> None:
    assert seed(db, SEED) == 3
    assert seed(db, SEED) == 0
    svc = ProfileService(db)
    assert [a.key for a in svc.list_attributes()] == ["probability", "dsa", "me"]
    svc.update_attribute("me", schemas.StatAttributeUpdate(name="Me", active=True, sort_order=2))
    svc.create_attribute(attr("extra"))
    svc.delete_attribute("probability")
    assert seed(db, SEED) == 0
    assert "probability" not in [a.key for a in svc.list_attributes(include_inactive=True)]


def test_seed_empty_section(db: Session) -> None:
    assert seed(db, {}) == 0


def test_real_seed_file_loads(db: Session) -> None:
    from pathlib import Path

    import yaml

    data = yaml.safe_load(Path("seed/stats.yaml").read_text())["stats"]
    assert seed(db, data) == 6
    assert len(ProfileService(db).stats_current().axes) == 6
