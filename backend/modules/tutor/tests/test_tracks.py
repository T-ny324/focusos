"""Learning tracks: progress maths, archive/restore round-trips, due items, topic moves, topic
references and the practice mirror. Uses its own fixtures (shared `db`/`client` only)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.core.types import PresetKind
from backend.modules.tracks.schemas import TrackCreate as PriorityTrackCreate
from backend.modules.tracks.service import TracksService
from backend.modules.tutor import progress, schemas
from backend.modules.tutor import service as tutor_service
from backend.modules.tutor.enums import TrackStatus
from backend.modules.tutor.models import TutorAttempt, TutorMastery
from backend.modules.tutor.service import (
    TopicArchivedError,
    TopicExistsError,
    TopicNotFoundError,
    TrackExistsError,
    TrackNotFoundError,
    TutorService,
)

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


@pytest.fixture
def svc(db: Session, monkeypatch: pytest.MonkeyPatch) -> TutorService:
    monkeypatch.setattr(tutor_service, "now_utc", lambda: NOW)
    tracks = TracksService(db)
    for key, name in (
        ("probability", "Probability"),
        ("leetcode", "LeetCode"),
        ("ml_pipelines", "ML pipelines"),
    ):
        tracks.create_track(
            PriorityTrackCreate(key=key, name=name, tier=1, default_preset=PresetKind.POMODORO)
        )
    s = TutorService(db)
    s.add_track(schemas.TrackCreate(name="Probability", plan_track_key="probability"))
    s.add_track(schemas.TrackCreate(name="Code", plan_track_key="leetcode"))
    s.add_track(schemas.TrackCreate(name="ML", plan_track_key="ml_pipelines", weight=2.0))
    s.add_track(schemas.TrackCreate(name="Empty"))
    for track, names in (
        ("probability", ["Bayes", "Expectation"]),
        ("code", ["Hashing", "Heap"]),
        ("ml", ["Training loop", "Debugging"]),
    ):
        for name in names:
            s.add_topic(track, name)
    return s


def _attempt(topic: str, **extra: object) -> schemas.AttemptCreate:
    return schemas.AttemptCreate.model_validate(
        {
            "topic": topic,
            "item": f"item on {topic}",
            "result": "correct",
            "hint_rung": 0,
            "target_seconds": 300,
            **extra,
        }
    )


def _attempt_count(db: Session) -> int:
    return int(db.scalar(select(func.count(TutorAttempt.id))) or 0)


# --- progress maths ------------------------------------------------------------------


def test_progress_maths_is_capped_and_skips_empty_tracks() -> None:
    assert progress.topic_term(5, 4) == 1.0
    assert progress.topic_term(2, 4) == 0.5
    assert progress.topic_term(4, 2) == 1.0
    assert progress.track_progress([], 4) is None
    assert progress.track_progress([2, 4], 4) == 75.0
    assert progress.track_progress([0, 0], 4) == 0.0
    assert progress.track_progress([3, 4], 2) == 100.0
    assert progress.overall_progress([(50.0, 1.0), (None, 1.0), (100.0, 3.0)]) == 87.5
    assert progress.overall_progress([(50.0, 0.0), (None, 2.0)]) is None
    assert progress.overall_progress([]) is None
    assert progress.mean_level([]) is None and progress.mean_level([1, 2]) == 1.5


def test_service_progress_counts_active_topics_of_active_tracks_only(svc: TutorService) -> None:
    svc.update_mastery("Bayes", 4)
    svc.update_mastery("Expectation", 2)
    svc.update_mastery("Hashing", 1)
    svc.update_mastery("Training loop", 4)
    out = svc.progress()
    by = {t.slug: t for t in out.tracks}
    assert set(by) == {"probability", "code", "ml", "empty"}
    assert by["probability"].progress == 75.0 and by["probability"].topics_seen == 2
    assert by["code"].progress == 12.5 and by["code"].topics_seen == 1
    assert by["ml"].progress == 50.0
    assert by["empty"].progress is None and by["empty"].topics == 0
    # Weighted mean over tracks with a value only: (75 + 12.5 + 2 * 50) / 4.
    assert out.overall == 46.9

    svc.update_track("probability", schemas.TrackUpdate(target_level=2))
    assert {t.slug: t.progress for t in svc.progress().tracks}["probability"] == 100.0

    svc.archive_topic("Debugging")
    assert {t.slug: t.progress for t in svc.progress().tracks}["ml"] == 100.0

    svc.archive_track("Code")
    out = svc.progress()
    assert [t.slug for t in out.tracks] == ["probability", "ml", "empty"]
    assert out.overall == 100.0
    full = svc.progress(include_archived=True)
    assert [t.slug for t in full.tracks] == ["probability", "ml", "empty", "code"]
    code = full.tracks[-1]
    assert code.status == TrackStatus.ARCHIVED and code.progress == 12.5
    assert full.overall == 100.0  # archived tracks never count


# --- archive / restore --------------------------------------------------------------------


def test_archiving_a_track_keeps_levels_and_attempts_and_restore_brings_them_back(
    svc: TutorService, db: Session
) -> None:
    svc.start_session(schemas.TutorSessionMode.DRILL_PROB, "g")
    svc.log_attempt(_attempt("Bayes", result="wrong", error_tags=["SETUP"]))
    svc.log_attempt(_attempt("Hashing"))
    svc.end_session(None)
    svc.update_mastery("Bayes", 3, notes="keep me")
    before = _attempt_count(db)

    track = svc.archive_track("Probability")
    assert track.status == TrackStatus.ARCHIVED and track.archived_at is not None
    assert {m.slug for m in svc.mastery()} == {"hashing", "heap", "training-loop", "debugging"}
    kept = {m.slug: m for m in svc.mastery(include_archived=True)}
    assert kept["bayes"].level == 3 and kept["bayes"].notes == "keep me"
    assert kept["bayes"].attempts == 1 and kept["bayes"].archived is True
    assert [d.topic for d in svc.due_items("2026-11-25")] == []
    assert [d.topic for d in svc.due_items("2026-11-25", include_archived=True)] == ["Bayes"]
    assert svc.error_tag_counts().counts[schemas.TutorErrorTag.SETUP] == 0
    assert svc.error_tag_counts(include_archived=True).counts[schemas.TutorErrorTag.SETUP] == 1
    assert [t.slug for t in svc.list_tracks()] == ["code", "ml", "empty"]
    assert [t.slug for t in svc.list_tracks(include_archived=True)][-1] == "probability"
    assert _attempt_count(db) == before
    assert db.scalar(select(func.count(TutorMastery.id))) == 2

    restored = svc.restore_track("probability")
    assert restored.status == TrackStatus.ACTIVE and restored.archived_at is None
    live = {m.slug: m for m in svc.mastery()}
    assert live["bayes"].level == 3 and live["bayes"].attempts == 1 and not live["bayes"].archived
    assert [d.topic for d in svc.due_items("2026-11-25")] == ["Bayes"]
    assert _attempt_count(db) == before
    assert svc.archive_track("probability").status == TrackStatus.ARCHIVED  # idempotent
    assert svc.archive_track("probability").status == TrackStatus.ARCHIVED


def test_logging_on_an_archived_topic_or_track_says_how_to_restore(svc: TutorService) -> None:
    svc.start_session(schemas.TutorSessionMode.DRILL_PROB, "g")
    svc.archive_topic("Bayes")
    with pytest.raises(TopicArchivedError, match=r"restore_topic\('bayes'\)"):
        svc.log_attempt(_attempt("Bayes"))
    svc.restore_topic("bayes")
    svc.log_attempt(_attempt("Bayes"))
    svc.archive_track("Code")
    with pytest.raises(TopicArchivedError, match=r"restore_track\('code'\)"):
        svc.log_attempt(_attempt("Hashing"))
    with pytest.raises(TopicArchivedError, match="archived"):
        svc.import_session(
            schemas.SessionImport.model_validate(
                {"mode": "learn", "goal": "g", "attempts": [_attempt("Heap").model_dump()]}
            )
        )


def test_due_items_exclude_archived_topics_but_not_their_neighbours(svc: TutorService) -> None:
    svc.start_session(schemas.TutorSessionMode.DRILL_PROB, "g")
    svc.log_attempt(_attempt("Bayes", result="wrong"))
    svc.log_attempt(_attempt("Expectation", result="wrong"))
    svc.end_session(None)
    assert [d.topic for d in svc.due_items("2026-11-25")] == ["Bayes", "Expectation"]
    svc.archive_topic("Bayes")
    assert [d.topic for d in svc.due_items("2026-11-25")] == ["Expectation"]
    assert [d.track for d in svc.due_items("2026-11-25", include_archived=True)] == [
        "probability",
        "probability",
    ]
    assert [m.slug for m in svc.list_topics("probability")] == ["expectation"]
    assert [t.archived for t in svc.list_topics("probability", include_archived=True)] == [
        True,
        False,
    ]
    svc.restore_topic("Bayes")
    assert [d.topic for d in svc.due_items("2026-11-25")] == ["Bayes", "Expectation"]


# --- topics: moves, references, mirror ------------------------------------------------------


def test_moving_a_topic_keeps_its_history_and_refuses_a_slug_clash(
    svc: TutorService, db: Session
) -> None:
    svc.start_session(schemas.TutorSessionMode.DRILL_CODE, "g")
    svc.log_attempt(_attempt("Heap"))
    svc.update_mastery("Heap", 2)
    moved = svc.move_topic("Heap", "ML")
    assert moved.track == "ml" and moved.slug == "heap"
    assert {m.slug: m.track for m in svc.mastery()}["heap"] == "ml"
    heap = next(m for m in svc.mastery() if m.slug == "heap")
    assert heap.level == 2 and heap.attempts == 1
    assert svc.get_track("code").topics_active == 1 and svc.get_track("ml").topics_active == 3
    svc.add_topic("code", "Heap")  # a new Code topic with the same slug is fine now
    with pytest.raises(TopicExistsError, match="already exists in track code"):
        svc.move_topic("ml:heap", "code")
    with pytest.raises(TrackNotFoundError, match="unknown track 'nope'"):
        svc.move_topic("ml:heap", "nope")


def test_topic_references_across_tracks(svc: TutorService) -> None:
    svc.add_topic("ML", "Hashing")  # same name as the Code topic
    with pytest.raises(ValueError, match="code:hashing, ml:hashing"):
        svc.resolve_topic("Hashing")
    assert svc.resolve_topic("code:hashing").track.slug == "code"
    assert svc.resolve_topic("ML/Hashing").track.slug == "ml"
    assert svc.resolve_topic("hashing", track="Code").track.slug == "code"
    svc.archive_topic("ml:hashing")
    assert svc.resolve_topic("Hashing").track.slug == "code"  # the live one wins
    with pytest.raises(TopicNotFoundError, match="unknown topic 'nothing'"):
        svc.resolve_topic("nothing")
    with pytest.raises(TopicNotFoundError, match="in track code"):
        svc.resolve_topic("code:bayes")
    assert svc.resolve_topic_slug("bayes").track == "probability"
    assert [t.slug for t in svc.topics_by_ids([1, 999])] == ["bayes"]


def test_practice_mirror_follows_the_plan_track_key(svc: TutorService, db: Session) -> None:
    svc.start_session(schemas.TutorSessionMode.DRILL_MIX, "g")
    prob = svc.log_attempt(_attempt("Bayes"))
    ml = svc.log_attempt(_attempt("Training loop"))
    assert prob.question_id is not None and ml.question_id is None
    kind = db.execute(
        text("SELECT kind, topics FROM questions WHERE id = :id"), {"id": prob.question_id}
    ).one()
    assert kind[0] == "probability" and "probability" in kind[1] and "bayes" in kind[1]
    summary = svc.end_session(None).summary
    assert summary is not None
    assert {(t.track, t.topic) for t in summary.topics} == {
        ("probability", "Bayes"),
        ("ml", "Training loop"),
    }


def test_track_fields_validate(svc: TutorService) -> None:
    with pytest.raises(ValueError, match="unknown plan_track_key 'nope'"):
        svc.add_track(schemas.TrackCreate(name="X", plan_track_key="nope"))
    with pytest.raises(ValueError, match="clashes with track 'code'"):
        svc.add_track(schemas.TrackCreate(name="code"))
    t = svc.update_track(
        "Empty",
        schemas.TrackUpdate(name="Empty renamed", plan_track_key="leetcode", weight=0.5),
    )
    assert (t.slug, t.name, t.plan_track_key, t.weight) == (
        "empty",
        "Empty renamed",
        "leetcode",
        0.5,
    )
    t = svc.update_track("empty", schemas.TrackUpdate(plan_track_key=None))
    assert t.plan_track_key is None and t.weight == 0.5
    with pytest.raises(TrackNotFoundError):
        svc.get_track("missing")


# --- API ----------------------------------------------------------------------------------


def test_tracks_api(client: TestClient) -> None:
    listed = client.get("/api/tutor/tracks").json()
    assert [t["slug"] for t in listed][:3] == [
        "leetcode-neetcode-150",
        "ml-from-scratch-numpy",
        "ml-frameworks-pytorch",
    ]
    assert all(t["status"] == "active" for t in listed) and len(listed) == 8

    r = client.post("/api/tutor/tracks", json={"name": "Rust", "plan_track_key": "leetcode"})
    assert r.status_code == 201 and r.json()["slug"] == "rust"
    assert client.post("/api/tutor/tracks", json={"name": "Rust"}).status_code == 409
    r = client.post("/api/tutor/tracks", json={"name": "Go", "plan_track_key": "nope"})
    assert r.status_code == 422 and "unknown plan_track_key" in r.json()["detail"]

    r = client.post("/api/tutor/topics", json={"track": "rust", "name": "Ownership"})
    assert r.status_code == 201 and r.json()["track"] == "rust"
    r = client.post("/api/tutor/topics", json={"track": "nope", "name": "x"})
    assert r.status_code == 404 and "unknown track 'nope'" in r.json()["detail"]
    r = client.post("/api/tutor/topics/ownership/move", json={"track": "LeetCode (NeetCode 150)"})
    assert r.status_code == 200 and r.json()["track"] == "leetcode-neetcode-150"
    assert client.get("/api/tutor/topics?track=rust").json() == []
    r = client.patch(
        "/api/tutor/topics/leetcode-neetcode-150:ownership", json={"name": "Borrowing"}
    )
    assert r.status_code == 200 and r.json()["slug"] == "borrowing"
    r = client.post("/api/tutor/topics/borrowing/archive")
    assert r.status_code == 200 and r.json()["archived"] is True
    assert "borrowing" not in {t["slug"] for t in client.get("/api/tutor/topics").json()}
    assert client.post("/api/tutor/topics/borrowing/restore").json()["archived"] is False

    r = client.patch("/api/tutor/tracks/rust", json={"weight": 2, "target_level": 3})
    assert r.status_code == 200 and (r.json()["weight"], r.json()["target_level"]) == (2.0, 3)
    assert client.post("/api/tutor/tracks/rust/archive").json()["status"] == "archived"
    assert "rust" not in {t["slug"] for t in client.get("/api/tutor/tracks").json()}
    assert "rust" in {
        t["slug"] for t in client.get("/api/tutor/tracks?include_archived=true").json()
    }
    assert client.post("/api/tutor/tracks/rust/restore").json()["status"] == "active"
    assert client.get("/api/tutor/tracks/missing").status_code == 404

    prog = client.get("/api/tutor/progress").json()
    assert set(prog) >= {"overall", "tracks", "computed_at", "day_key", "include_archived"}
    assert {t["slug"] for t in prog["tracks"]} >= {"rust", "leetcode-neetcode-150"}
    assert {t["progress"] for t in prog["tracks"] if t["slug"] == "rust"} == {None}
    assert client.get("/api/tutor/mastery?include_archived=true").status_code == 200


# --- review follow-ups ----------------------------------------------------------------------


def test_track_names_cannot_collide_with_another_track(svc: TutorService) -> None:
    with pytest.raises(TrackExistsError, match="clashes with track 'code'"):
        svc.update_track("ML", schemas.TrackUpdate(name="Code"))
    with pytest.raises(TrackExistsError, match="clashes with track 'code'"):
        svc.update_track("ML", schemas.TrackUpdate(name="code"))  # another track's slug
    with pytest.raises(TrackExistsError, match="clashes with track 'ml'"):
        svc.add_track(schemas.TrackCreate(name="ML"))
    assert svc.update_track("ML", schemas.TrackUpdate(name="ML")).slug == "ml"  # own name
    assert svc.update_track("ML", schemas.TrackUpdate(name="Machine learning")).slug == "ml"
    assert svc.get_track("Machine learning").slug == "ml"
    assert svc.get_track("ml").slug == "ml"


def test_restoring_a_topic_inside_an_archived_track_points_at_the_track(
    svc: TutorService,
) -> None:
    svc.archive_topic("Hashing")
    svc.archive_track("code")
    with pytest.raises(TopicArchivedError, match=r"restore_track\('code'\)"):
        svc.restore_topic("Hashing")
    svc.restore_track("code")
    assert svc.restore_topic("Hashing").archived is False


def test_topic_names_with_slashes_work_over_the_api(client: TestClient) -> None:
    for ref in ("Conditional/Bayes", "Conditional%2FBayes", "probability-quant:conditional-bayes"):
        r = client.post(f"/api/tutor/topics/{ref}/archive")
        assert r.status_code == 200 and r.json()["active"] is False, ref
        r = client.post(f"/api/tutor/topics/{ref}/restore")
        assert r.status_code == 200 and r.json()["active"] is True, ref
    r = client.patch("/api/tutor/topics/Stack/queue", json={"sort_order": 9})
    assert r.status_code == 200 and r.json()["slug"] == "stack-queue"
    r = client.post(
        "/api/tutor/topics/Maths/number theory/move", json={"track": "C++ (Prinz & Prinz)"}
    )
    assert r.status_code == 200 and r.json()["track"] == "c-prinz-prinz"


def test_seed_skips_topics_that_were_moved(svc: TutorService, db: Session) -> None:
    from backend.modules.tutor.service import seed

    data = {"tracks": [{"name": "Code", "topics": ["Hashing", "Heap", "Graphs"]}]}
    svc.move_topic("Heap", "ML")
    assert seed(db, data) == 1  # only Graphs is new; the moved Heap is not re-created
    assert [t.slug for t in svc.list_topics("code")] == ["hashing", "graphs"]
    assert seed(db, data) == 0


def test_legacy_prefixed_slugs_still_resolve(client: TestClient) -> None:
    """Slugs from before the migration (`ml-training-loop`) name the track by prefix."""
    for old, track, new in (
        ("ml-training-loop", "ml-frameworks-pytorch", "training-loop"),
        ("scratch-pca-via-svd", "ml-from-scratch-numpy", "pca-via-svd"),
        ("c-templates", "c-prinz-prinz", "templates"),
        ("agents-embeddings-rag", "agentic-ai", "embeddings-rag"),
    ):
        r = client.patch(f"/api/tutor/topics/{old}", json={"sort_order": 1})
        assert r.status_code == 200 and (r.json()["track"], r.json()["slug"]) == (track, new), old
    assert client.patch("/api/tutor/topics/ml-nope", json={"sort_order": 1}).status_code == 404
