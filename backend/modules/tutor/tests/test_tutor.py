from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from backend.core.domain_events import TutorSessionEnded
from backend.core.events import bus
from backend.modules.practice.service import PracticeService
from backend.modules.tutor import schemas
from backend.modules.tutor.enums import (
    TutorErrorTag,
    TutorResult,
    TutorSessionMode,
)
from backend.modules.tutor.service import (
    AttemptNotFoundError,
    SessionNotFoundError,
    SessionStateError,
    TopicExistsError,
    TopicNotFoundError,
    TutorService,
    review_interval,
    seed,
)
from backend.modules.tutor.tests.conftest import NOW, TODAY, Freeze

R = TutorResult


def attempt(
    sid: int,
    *,
    result: str = "correct",
    track: str | None = None,
    topic: str = "Expectation",
    item: str = "Coupon collector",
    rung: int = 0,
    secs: int | None = 60,
    target: int = 120,
    **extra: object,
) -> schemas.AttemptCreate:
    return schemas.AttemptCreate.model_validate(
        {
            "session_id": sid,
            "track": track,
            "topic": topic,
            "item": item,
            "result": result,
            "hint_rung": rung,
            "time_seconds": secs,
            "target_seconds": target,
            **extra,
        }
    )


def open_session(svc: TutorService) -> int:
    return svc.start_session(TutorSessionMode.DRILL_PROB, "warm up").id


# --- rule table ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("result", "rung", "secs", "parent", "expected"),
    [
        (R.WRONG, 0, 10, None, 0),
        (R.CORRECT, 4, 10, None, 0),
        (R.RIGHT_IDEA_FLAWED, 0, 10, None, 2),
        (R.CORRECT, 2, 10, None, 2),
        (R.CORRECT, 3, 10, None, 2),
        (R.CORRECT, 0, 60, 3, 14),
        (R.CORRECT, 0, 60, 14, 30),
        (R.CORRECT, 0, 60, 30, 30),
        (R.CORRECT, 0, 60, None, 5),
        (R.CORRECT, 0, 200, 3, 5),  # slow with a parent: not the variant branch
        (R.CORRECT, 0, None, 3, 5),
        (R.CORRECT, 1, 60, None, 3),
        (R.CORRECT_TOO_SLOW, 0, 300, None, 3),
        (R.CORRECT_TOO_SLOW, 1, 300, 14, 3),
    ],
)
def test_review_rule_table(
    result: TutorResult, rung: int, secs: int | None, parent: int | None, expected: int
) -> None:
    assert review_interval(result, rung, secs, 120, parent) == expected


def test_next_due_and_variant_repeat_success(svc: TutorService) -> None:
    sid = open_session(svc)
    a = svc.log_attempt(attempt(sid, result="wrong"))
    assert (a.interval_days, a.next_due) == (0, TODAY)
    b = svc.log_attempt(attempt(sid, item="variant", is_variant_of=a.id, secs=30))
    assert b.interval_days == 14  # on-target variant of a wrong attempt (parent interval 0)
    c = svc.log_attempt(attempt(sid, item="v2", is_variant_of=b.id, secs=30))
    assert c.interval_days == 30  # parent interval >= 14: repeat success
    d = svc.log_attempt(attempt(sid, item="v3", is_variant_of=c.id, secs=30))
    assert d.interval_days == 30
    assert d.next_due == "2026-12-05"


def test_validation_errors(svc: TutorService) -> None:
    sid = open_session(svc)
    with pytest.raises(AttemptNotFoundError):
        svc.log_attempt(attempt(sid, is_variant_of=999))
    with pytest.raises(TopicNotFoundError, match="Expectation"):
        svc.log_attempt(attempt(sid, topic="nope"))
    with pytest.raises(SessionNotFoundError):
        svc.log_attempt(attempt(999))
    with pytest.raises(ValueError, match="valid values"):
        attempt(sid, result="bogus")
    with pytest.raises(ValueError):
        attempt(sid, rung=5)
    with pytest.raises(ValueError):
        attempt(sid, target=0)
    with pytest.raises(ValueError):
        attempt(sid, secs=-1)
    a = attempt(
        sid, track="probability", result="Correct", error_tags=["setup", "SETUP", "pattern-miss"]
    )
    assert a.track == "probability" and a.result == TutorResult.CORRECT
    assert a.error_tags == [TutorErrorTag.SETUP, TutorErrorTag.PATTERN_MISS]


def test_ended_session_rejects_attempts(svc: TutorService) -> None:
    sid = open_session(svc)
    svc.end_session(sid, None, None, [])
    with pytest.raises(SessionStateError):
        svc.log_attempt(attempt(sid))


# --- supersede ----------------------------------------------------------------------


def test_supersede_by_variant_and_item_text(svc: TutorService) -> None:
    sid = open_session(svc)
    a = svc.log_attempt(attempt(sid, item="Dice game"))
    b = svc.log_attempt(attempt(sid, item="  dice GAME ", result="wrong"))
    other = svc.log_attempt(attempt(sid, item="Cards"))
    v = svc.log_attempt(attempt(sid, item="Cards variant", is_variant_of=other.id))
    due = svc.due_items(as_of="2027-01-01")
    ids = {d.attempt_id for d in due}
    assert ids == {b.id, v.id}
    assert a.id not in ids and other.id not in ids
    assert svc.recent_sessions()  # sanity


def test_same_item_other_topic_not_superseded(svc: TutorService) -> None:
    sid = open_session(svc)
    a = svc.log_attempt(attempt(sid, item="X"))
    svc.log_attempt(attempt(sid, item="X", topic="Conditional probability"))
    assert a.id in {d.attempt_id for d in svc.due_items(as_of="2027-01-01")}


# --- practice mirror ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("track", "topic", "result", "kind", "outcome"),
    [
        ("Probability", "Expectation", "correct", "probability", "solved"),
        ("Finance", "Options", "right_idea_flawed", "brainteaser", "hint"),
        ("Code", "Dynamic programming", "wrong", "leetcode", "failed"),
    ],
)
def test_practice_mirror(
    svc: TutorService, db: Session, track: str, topic: str, result: str, kind: str, outcome: str
) -> None:
    sid = open_session(svc)
    out = svc.log_attempt(
        attempt(sid, track=track, topic=topic, result=result, secs=90, notes="insight")
    )
    assert out.question_id is not None
    qs = PracticeService(db).list_questions()
    assert len(qs) == 1
    q = qs[0]
    assert q.id == out.question_id
    assert (q.kind.value, q.outcome.value, q.source) == (kind, outcome, "Claude tutor")
    assert q.topics == [track.lower(), svc.resolve_topic(topic).slug]
    assert q.time_minutes == 1.5 and q.insight == "insight"
    assert q.review_item_id is None
    assert PracticeService(db).queue_summary().total_items == 0


def test_track_without_plan_key_is_not_mirrored(svc: TutorService, db: Session) -> None:
    """Only probability / brainteasers / leetcode tracks mirror into the practice log."""
    sid = open_session(svc)
    out = svc.log_attempt(attempt(sid, track="Statistics", topic="Regression"))
    assert out.question_id is None and out.track == "statistics"
    assert PracticeService(db).list_questions() == []


# --- mastery ------------------------------------------------------------------------


def test_mastery_progress_and_update(svc: TutorService) -> None:
    before = {m.topic: m for m in svc.mastery()}
    assert len(before) == 5 and before["Expectation"].level == 0
    assert before["Expectation"].label == "Unseen" and before["Expectation"].next_due is None
    sid = open_session(svc)
    svc.log_attempt(attempt(sid, result="wrong", item="a"))
    svc.log_attempt(attempt(sid, item="b"))
    m = {x.topic: x for x in svc.mastery()}["Expectation"]
    assert (m.level, m.label, m.last_seen, m.next_due) == (1, "Exposed", TODAY, TODAY)
    out = svc.update_mastery("expectation", 3, "solid", track="Probability")
    assert (out.level, out.label, out.notes) == (3, "Independent", "solid")
    svc.log_attempt(attempt(sid, item="c"))
    after = svc.update_mastery("Expectation", 4)
    assert after.level == 4 and after.notes == "solid"  # level untouched by attempts; notes kept
    with pytest.raises(ValueError):
        svc.update_mastery("Expectation", 5)


def test_inactive_topics_hidden_from_mastery(svc: TutorService) -> None:
    t = svc.list_topics("Finance")[0]
    svc.update_topic(str(t.id), active=False)
    assert "Options" not in {m.topic for m in svc.mastery()}
    assert svc.resolve_topic("options", "Finance").id == t.id  # exact inactive match ok


# --- topics -------------------------------------------------------------------------


def test_topics(svc: TutorService) -> None:
    assert [t.name for t in svc.list_topics()] == [
        "Conditional probability",
        "Expectation",
        "Regression",
        "Options",
        "Dynamic programming",
    ]
    new = svc.add_topic("Probability", "Bayes' rule / odds")
    assert new.slug == "bayes-rule-odds" and new.sort_order == 2
    with pytest.raises(TopicExistsError):
        svc.add_topic("probability", "bayes rule odds")
    svc.update_topic(str(new.id), name="Bayes", sort_order=-1)
    assert svc.list_topics("Probability")[0].name == "Bayes"
    with pytest.raises(TopicNotFoundError):
        svc.update_topic("999", active=False)
    assert svc.resolve_topic("dynamic-programming", "Code").name == "Dynamic programming"


def test_seed_idempotent(db: Session, freeze: Freeze) -> None:
    data = {
        "tracks": [
            {"name": "Probability", "topics": ["Counting"]},
            {"name": "Code", "topics": ["Graphs"]},
        ]
    }
    assert seed(db, data) == 4  # 2 tracks + 2 topics
    assert seed(db, data) == 0
    assert len(TutorService(db).list_topics()) == 2


# --- sessions -----------------------------------------------------------------------


def test_one_open_session(svc: TutorService) -> None:
    s = svc.start_session(TutorSessionMode.LEARN, "Bayes")
    with pytest.raises(SessionStateError, match=rf"session {s.id} \(Bayes\) is still open"):
        svc.start_session(TutorSessionMode.MOCK, "other")
    svc.end_session(s.id, None, None, [])
    with pytest.raises(SessionStateError):
        svc.end_session(s.id, None, None, [])
    svc.start_session(TutorSessionMode.MOCK, "other")
    with pytest.raises(SessionNotFoundError):
        svc.get_session(999)


def test_end_summary_maths(svc: TutorService, freeze: Freeze) -> None:
    s = svc.start_session(TutorSessionMode.DRILL_MIX, "mix")
    sid = s.id
    svc.log_attempt(attempt(sid, item="1", secs=60))  # correct on target
    svc.log_attempt(attempt(sid, item="2", result="wrong", secs=200, error_tags=["SETUP", "EDGE"]))
    svc.log_attempt(
        attempt(sid, item="3", result="right_idea_flawed", rung=2, secs=None, error_tags=["SETUP"])
    )
    svc.log_attempt(
        attempt(sid, item="4", track="Code", topic="Dynamic programming", result="correct_too_slow")
    )
    freeze(NOW + timedelta(minutes=42, seconds=30))
    out = svc.end_session(sid, "gains", "habits", ["next a", "next b"])
    sm = out.summary
    assert sm is not None
    assert sm.attempts == 4
    assert sm.by_result == {R.CORRECT: 1, R.WRONG: 1, R.RIGHT_IDEA_FLAWED: 1, R.CORRECT_TOO_SLOW: 1}
    assert sm.score == 0.56  # (1 + 0 + .5 + .75) / 4 = 0.5625
    assert sm.avg_hint_rung == 0.5
    assert sm.pct_on_target == 67  # 3 timed: 60 ok, 200 slow, 60 ok
    assert sm.error_tag_counts[TutorErrorTag.SETUP] == 2
    assert sm.error_tag_counts[TutorErrorTag.EDGE] == 1
    assert sm.error_tag_counts[TutorErrorTag.COMMS] == 0 and len(sm.error_tag_counts) == 11
    assert [(t.track, t.topic, t.attempts) for t in sm.topics] == [
        ("probability", "Expectation", 3),
        ("code", "Dynamic programming", 1),
    ]
    assert sm.duration_minutes == 42.5
    assert out.next_session_plan == ["next a", "next b"] and out.gains == "gains"
    again = svc.get_session(sid)
    assert again.summary == sm


def test_empty_summary_and_recent(svc: TutorService, freeze: Freeze) -> None:
    a = svc.start_session(TutorSessionMode.REVIEW, "a")
    sm = svc.end_session(a.id, None, None, []).summary
    assert sm is not None and sm.score is None and sm.avg_hint_rung is None
    assert sm.pct_on_target is None
    freeze(NOW + timedelta(hours=1))
    b = svc.start_session(TutorSessionMode.REVIEW, "b")
    rec = svc.recent_sessions(5)
    assert [r.id for r in rec] == [b.id, a.id]
    assert rec[0].summary is None and rec[1].summary is not None
    assert len(svc.recent_sessions(1)) == 1


# --- error tags ---------------------------------------------------------------------


def test_error_tag_filters(svc: TutorService, freeze: Freeze) -> None:
    s1 = open_session(svc)
    svc.log_attempt(attempt(s1, item="a", result="wrong", error_tags=["SETUP"]))
    svc.end_session(s1, None, None, [])
    freeze(NOW + timedelta(days=3))
    s2 = open_session(svc)
    svc.log_attempt(attempt(s2, item="b", result="wrong", error_tags=["SETUP", "ALGEBRA"]))
    allc = svc.error_tag_counts()
    assert allc.counts[TutorErrorTag.SETUP] == 2 and allc.attempts_considered == 2
    assert allc.sessions_considered == 2 and len(allc.counts) == 11
    recent = svc.error_tag_counts(last_n_sessions=1)
    assert recent.counts[TutorErrorTag.SETUP] == 1 and recent.sessions_considered == 1
    since = svc.error_tag_counts(since="2026-11-06")
    assert since.attempts_considered == 1 and since.counts[TutorErrorTag.ALGEBRA] == 1
    both = svc.error_tag_counts(since="2026-11-10", last_n_sessions=1)
    assert both.attempts_considered == 0


# --- due items ----------------------------------------------------------------------


def test_due_ordering_and_overdue(svc: TutorService, freeze: Freeze) -> None:
    sid = open_session(svc)
    five = svc.log_attempt(attempt(sid, item="five"))  # due 11-10
    wrong = svc.log_attempt(attempt(sid, item="wrong", result="wrong"))  # due 11-05
    two = svc.log_attempt(attempt(sid, item="two", result="right_idea_flawed"))  # due 11-07
    freeze(NOW + timedelta(days=6))  # 11-11
    due = svc.due_items()
    assert [d.attempt_id for d in due] == [wrong.id, two.id, five.id]
    assert [d.days_overdue for d in due] == [6, 4, 1]
    assert [d.attempt_id for d in svc.due_items(as_of="2026-11-05")] == [wrong.id]
    d = due[0]
    assert (d.topic, d.track, d.result, d.interval_days) == (
        "Expectation",
        "probability",
        R.WRONG,
        0,
    )


# --- habit notes --------------------------------------------------------------------


def test_habit_notes(svc: TutorService, freeze: Freeze) -> None:
    svc.add_habit_note("  rushes setup ")
    freeze(NOW + timedelta(minutes=1))
    svc.add_habit_note("skips sanity checks")
    assert [n.text for n in svc.habit_notes()] == ["rushes setup", "skips sanity checks"]
    with pytest.raises(ValueError):
        svc.add_habit_note("   ")


# --- import and time zones ----------------------------------------------------------


def test_import_leaves_open_session_alone(svc: TutorService) -> None:
    open_one = svc.start_session(TutorSessionMode.LEARN, "live")
    started = datetime(2026, 7, 10, 18, 0, tzinfo=UTC)
    imp = schemas.SessionImport.model_validate(
        {
            "mode": "Mock",
            "goal": "old mock",
            "started_at": started.isoformat(),
            "ended_at": (started + timedelta(minutes=30)).isoformat(),
            "gains": "g",
            "next_session_plan": ["x"],
            "attempts": [
                {
                    "track": "probability",
                    "topic": "expectation",
                    "item": "q1",
                    "result": "wrong",
                    "target_seconds": 60,
                },
                {
                    "track": "Code",
                    "topic": "Dynamic programming",
                    "item": "q2",
                    "result": "correct",
                    "target_seconds": 60,
                    "time_seconds": 30,
                    "attempted_at": (started + timedelta(minutes=20)).isoformat(),
                },
            ],
        }
    )
    out = svc.import_session(imp)
    assert out.imported and out.ended_at is not None and out.summary is not None
    assert out.summary.attempts == 2
    assert out.summary.duration_minutes == 30.0
    assert out.started_at.isoformat() == "2026-07-10T19:00:00+01:00"
    assert svc.get_session(open_one.id).ended_at is None
    due = {d.item: d for d in svc.due_items(as_of="2026-07-10")}
    assert "q1" in due
    # q1 logged at started + 0 min, q2 at +20 min
    with pytest.raises(TopicNotFoundError):
        svc.import_session(
            schemas.SessionImport.model_validate(
                {
                    "mode": "mock",
                    "goal": "bad",
                    "attempts": [
                        {
                            "track": "Finance",
                            "topic": "zzz",
                            "item": "q",
                            "result": "correct",
                            "target_seconds": 5,
                        }
                    ],
                }
            )
        )


def test_london_offsets(svc: TutorService, freeze: Freeze) -> None:
    freeze(datetime(2026, 7, 1, 12, 0, tzinfo=UTC))
    s = svc.start_session(TutorSessionMode.LEARN, "summer")
    assert s.started_at.isoformat() == "2026-07-01T13:00:00+01:00"
    a = svc.log_attempt(attempt(s.id))
    assert a.attempted_at.isoformat().endswith("+01:00")
    freeze(datetime(2026, 12, 1, 12, 0, tzinfo=UTC))
    assert svc.add_habit_note("n").created_at.isoformat() == "2026-12-01T12:00:00+00:00"


def test_attempt_and_end_default_to_open_session(svc: TutorService) -> None:
    """No `session_id` → the one open session; a clear error when there is none."""
    data = attempt(0).model_copy(update={"session_id": None})
    assert data.session_id is None
    with pytest.raises(SessionStateError, match="no tutor session is open"):
        svc.log_attempt(data)
    with pytest.raises(SessionStateError, match="no tutor session is open"):
        svc.end_session(None)
    with pytest.raises(SessionNotFoundError, match="no tutor session is open"):
        svc.current_session()

    sid = open_session(svc)
    assert svc.current_session().id == sid
    assert svc.log_attempt(data).session_id == sid
    ended = svc.end_session(None, "g", None, [])
    assert ended.id == sid and ended.ended_at is not None
    assert ended.summary is not None and ended.summary.attempts == 1
    with pytest.raises(SessionNotFoundError):
        svc.current_session()


def test_end_session_publishes_event_with_attempt_count(svc: TutorService) -> None:
    sid = open_session(svc)
    svc.log_attempt(attempt(sid))
    svc.log_attempt(attempt(sid, item="Birthday paradox"))
    before = len(bus.published)
    svc.end_session(sid, "g", None, [])
    events = [e for e in bus.published[before:] if isinstance(e, TutorSessionEnded)]
    assert len(events) == 1
    assert events[0].session_id == sid and events[0].attempts == 2
    assert events[0].day_key == TODAY
    # imports never publish it
    before = len(bus.published)
    svc.import_session(
        schemas.SessionImport.model_validate(
            {"mode": "learn", "goal": "old", "attempts": [], "next_session_plan": []}
        )
    )
    assert not any(isinstance(e, TutorSessionEnded) for e in bus.published[before:])


def test_mastery_reports_attempt_counts(svc: TutorService) -> None:
    sid = open_session(svc)
    svc.log_attempt(attempt(sid))
    svc.log_attempt(attempt(sid, item="Birthday paradox", result="wrong"))
    svc.log_attempt(attempt(sid, topic="Conditional probability"))
    by_topic = {m.topic: m for m in svc.mastery()}
    assert by_topic["Expectation"].attempts == 2
    assert by_topic["Conditional probability"].attempts == 1
    assert by_topic["Regression"].attempts == 0
    assert svc.update_mastery("Expectation", 3).attempts == 2


def test_end_session_event_is_dated_by_the_end_time(svc: TutorService, freeze: Freeze) -> None:
    """A session that straddles the 04:00 rollover belongs to the day it ended."""
    freeze(datetime(2026, 11, 6, 2, 30, tzinfo=UTC))  # 02:30 London: still day 2026-11-05
    sid = open_session(svc)
    assert svc.get_session(sid).day_key == "2026-11-05"
    svc.log_attempt(attempt(sid))
    freeze(datetime(2026, 11, 6, 5, 0, tzinfo=UTC))  # after the rollover
    before = len(bus.published)
    svc.end_session(sid, None, None, [])
    event = next(e for e in bus.published[before:] if isinstance(e, TutorSessionEnded))
    assert event.day_key == "2026-11-06" and event.attempts == 1
