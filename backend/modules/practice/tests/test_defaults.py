"""Friction-budget helpers (BRIEF §7, log a question < 20 s): quick defaults + tag autocomplete."""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from backend.core.types import QuestionKind
from backend.modules.practice import schemas
from backend.modules.practice.service import PracticeService
from backend.modules.practice.tests.conftest import NOW, LogFn

P, B, L = QuestionKind.PROBABILITY, QuestionKind.BRAINTEASER, QuestionKind.LEETCODE


def minutes_ago(n: int) -> datetime:
    return NOW - timedelta(minutes=n)


# --- quick_defaults -----------------------------------------------------------------------


def test_quick_defaults_on_empty_db(svc: PracticeService) -> None:
    assert svc.quick_defaults() == schemas.QuickDefaults(
        kind=P, source=None, language=None, recent_sources=[], recent_topics=[]
    )
    assert svc.quick_defaults(L).kind == L


def test_quick_defaults_kind_follows_most_recent_question(log: LogFn, svc: PracticeService) -> None:
    log(kind=L, source="LeetCode", language="C++", topics=["dp"], logged_at=minutes_ago(120))
    log(kind=P, source="Green book", topics=["expectation"], logged_at=minutes_ago(60))

    d = svc.quick_defaults()
    assert d.kind == P
    assert d.source == "Green book"
    assert d.language is None
    assert d.recent_sources == ["Green book"]
    assert d.recent_topics == ["expectation"]

    d = svc.quick_defaults(L)
    assert d.kind == L
    assert d.source == "LeetCode"
    assert d.language == "C++"
    assert d.recent_sources == ["LeetCode"]
    assert d.recent_topics == ["dp"]

    d = svc.quick_defaults(B)
    assert d == schemas.QuickDefaults(
        kind=B, source=None, language=None, recent_sources=[], recent_topics=[]
    )


def test_quick_defaults_most_recent_wins_over_newest_id(log: LogFn, svc: PracticeService) -> None:
    """Ordering is by logged_at, not insertion order (back-dated logs are common)."""
    log(kind=L, source="newer", language="Python", logged_at=minutes_ago(10))
    log(kind=L, source="older", language="C++", logged_at=minutes_ago(300))
    d = svc.quick_defaults()
    assert d.kind == L
    assert (d.source, d.language) == ("newer", "Python")
    assert d.recent_sources == ["newer", "older"]


def test_recent_sources_distinct_most_recent_first_capped_at_8(
    log: LogFn, svc: PracticeService
) -> None:
    for i in range(10):
        log(source=f"src{i}", logged_at=minutes_ago(100 - i))  # src9 is the most recent
    log(source="src3", logged_at=minutes_ago(1))  # repeat bumps src3 to the top
    d = svc.quick_defaults(P)
    assert d.source == "src3"
    assert d.recent_sources == ["src3", "src9", "src8", "src7", "src6", "src5", "src4", "src2"]


def test_recent_topics_by_frequency_then_recency(log: LogFn, svc: PracticeService) -> None:
    log(topics=["a", "b"], logged_at=minutes_ago(30))
    log(topics=["b", "c"], logged_at=minutes_ago(20))
    log(topics=["c", "d"], logged_at=minutes_ago(10))
    # counts b=2, c=2, a=1, d=1; c and d were used more recently than b and a
    assert svc.quick_defaults(P).recent_topics == ["c", "b", "d", "a"]


def test_recent_topics_capped_at_12_and_restricted_to_kind(
    log: LogFn, svc: PracticeService
) -> None:
    log(kind=L, source="LeetCode", topics=["dp"], logged_at=minutes_ago(5))
    log(topics=[f"t{i:02d}" for i in range(15)], logged_at=minutes_ago(1))
    probability = svc.quick_defaults(P).recent_topics
    assert len(probability) == 12
    assert "dp" not in probability
    assert svc.quick_defaults(L).recent_topics == ["dp"]


def test_quick_defaults_endpoint(client: TestClient) -> None:
    client.post(
        "/api/practice/questions",
        json={
            "kind": "leetcode",
            "source": "LeetCode",
            "language": "C++",
            "topics": ["Two Pointers"],
            "outcome": "solved",
        },
    )
    r = client.get("/api/practice/quick-defaults")
    assert r.status_code == 200
    assert r.json() == {
        "kind": "leetcode",
        "source": "LeetCode",
        "language": "C++",
        "recent_sources": ["LeetCode"],
        "recent_topics": ["two-pointers"],
    }
    r = client.get("/api/practice/quick-defaults", params={"kind": "brainteaser"})
    assert r.json()["kind"] == "brainteaser"
    assert r.json()["source"] is None
    assert client.get("/api/practice/quick-defaults", params={"kind": "nope"}).status_code == 422


# --- tag_autocomplete -------------------------------------------------------------------


def test_tag_autocomplete_prefix_most_used_first(log: LogFn, svc: PracticeService) -> None:
    log(topics=["dp", "two-pointers"], logged_at=minutes_ago(30))
    log(topics=["dp", "dfs"], logged_at=minutes_ago(20))
    log(kind=L, source="LeetCode", topics=["dfs", "dp-bitmask"], logged_at=minutes_ago(10))
    # counts dfs=2, dp=2 (dfs used more recently), dp-bitmask=1 (recent), two-pointers=1
    assert svc.tag_autocomplete("") == ["dfs", "dp", "dp-bitmask", "two-pointers"]
    assert svc.tag_autocomplete("d") == ["dfs", "dp", "dp-bitmask"]
    assert svc.tag_autocomplete("dp") == ["dp", "dp-bitmask"]
    assert svc.tag_autocomplete("DP_B") == ["dp-bitmask"]  # prefix is normalised too
    assert svc.tag_autocomplete(" Dp ") == ["dp", "dp-bitmask"]
    assert svc.tag_autocomplete("zzz") == []


def test_tag_autocomplete_kind_and_limit(log: LogFn, svc: PracticeService) -> None:
    log(topics=["dp", "bayes"], logged_at=minutes_ago(30))
    log(kind=L, source="LeetCode", topics=["dp", "dfs"], logged_at=minutes_ago(10))
    # within one kind every topic was used once at the same time -> alphabetical
    assert svc.tag_autocomplete("", kind=L) == ["dfs", "dp"]
    assert svc.tag_autocomplete("", kind=P) == ["bayes", "dp"]
    assert svc.tag_autocomplete("", kind=B) == []
    assert svc.tag_autocomplete("", limit=1) == ["dp"]
    assert svc.tag_autocomplete("", limit=0) == ["dp"]  # floor of 1


def test_tag_autocomplete_ties_alphabetical(log: LogFn, svc: PracticeService) -> None:
    log(topics=["zeta", "alpha", "mid"], logged_at=NOW)
    assert svc.tag_autocomplete("") == ["alpha", "mid", "zeta"]


def test_tags_endpoint(client: TestClient) -> None:
    for kind, topics in (("probability", ["Bayes", "two envelopes"]), ("leetcode", ["two sum"])):
        client.post(
            "/api/practice/questions",
            json={"kind": kind, "source": "s", "outcome": "solved", "topics": topics},
        )
    # all used once; the leetcode question was logged last, so its topic is the most recent
    assert client.get("/api/practice/tags").json() == ["two-sum", "bayes", "two-envelopes"]
    assert client.get("/api/practice/tags", params={"prefix": "two"}).json() == [
        "two-sum",
        "two-envelopes",
    ]
    assert client.get(
        "/api/practice/tags", params={"prefix": "two", "kind": "leetcode"}
    ).json() == ["two-sum"]
    assert client.get("/api/practice/tags", params={"limit": 1}).json() == ["two-sum"]
    assert client.get("/api/practice/tags", params={"limit": 0}).status_code == 422
