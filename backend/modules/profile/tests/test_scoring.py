from __future__ import annotations

from backend.modules.profile import scoring
from backend.modules.profile.scoring import SourceResult, TopicStat, WeightedSource


def topic(name: str, level: int, last_seen: str | None = None, attempts: int = 0) -> TopicStat:
    return TopicStat(
        track="probability", topic=name, level=level, last_seen=last_seen, attempts=attempts
    )


def test_tutor_track_mean_of_seen_topics_and_basis() -> None:
    topics = [
        topic("A", 4, attempts=20),
        topic("B", 0, last_seen="2026-11-01", attempts=17),  # seen via last_seen, level 0
        topic("C", 2, attempts=0),
        topic("D", 0),  # never seen: excluded
    ]
    r = scoring.score_tutor_track(topics, "probability")
    assert r.score == 50.0  # mean(4,0,2)/4
    assert r.n == 37
    assert r.confidence == 0.93  # 37/40
    assert r.basis == "probability: 3/4 topics seen, mean 2.0/4; 37 attempts"


def test_tutor_track_no_seen_topics_is_none_not_zero() -> None:
    r = scoring.score_tutor_track([topic("A", 0)], "probability")
    assert r.score is None and r.confidence == 0 and r.n == 0
    assert scoring.score_tutor_track([], "probability").score is None


def test_tutor_track_filters_by_track_and_prefixes() -> None:
    topics = [
        TopicStat("code", "ML: trees", 4, None, 10),
        TopicStat("code", "ml: svm", 2, None, 10),
        TopicStat("code", "DP", 1, None, 10),
        TopicStat("probability", "ML: nope", 4, None, 10),
    ]
    assert scoring.score_tutor_track(topics, "code", topic_prefix="ML:").score == 75.0
    assert scoring.score_tutor_track(topics, "code", exclude_prefix="ML:").score == 25.0
    assert scoring.score_tutor_track(topics, "code").score == round(7 / 3 / 4 * 100, 1)


def test_tutor_confidence_caps_at_one() -> None:
    assert scoring.score_tutor_track([topic("A", 1, attempts=400)], "probability").confidence == 1.0


def test_track_practice() -> None:
    r = scoring.score_track_practice("probability", 11, 32)
    assert r.score == 34.4
    assert r.confidence == 0.8
    assert r.basis == "probability: 11/32 solved in 90 d (34%)"
    assert scoring.score_track_practice("x", 1, 100, 30).confidence == 1.0
    none = scoring.score_track_practice("x", 0, 0)
    assert none.score is None and none.confidence == 0


def test_track_progress() -> None:
    r = scoring.score_track_progress("wifi_scanner", [100, 100, 10, 10, 5, 3], 2)
    assert r.score == 38.0
    assert r.n == 6 and r.confidence == 1.0
    assert r.basis == "wifi_scanner: 2/6 items done, mean 38%"
    assert scoring.score_track_progress("t", [50, 50], 0).confidence == 0.4
    assert scoring.score_track_progress("t", [], 0).score is None
    assert scoring.unknown_track("zz").basis == "track 'zz' not found"
    assert scoring.unknown_track("zz").score is None


def test_self_rating() -> None:
    r = scoring.score_self_rating(40, "2026-11-15")
    assert r.score == 40.0 and r.confidence == 0.3 and r.n == 0
    assert r.basis == "self-rated 40/100 on 2026-11-15"
    assert scoring.score_self_rating(0, None).score == 0.0  # a real zero is data
    assert scoring.score_self_rating(None, None).score is None


def ws(
    score: float | None, conf: float, weight: float = 1, fallback: bool = False
) -> WeightedSource:
    return WeightedSource(weight, fallback, SourceResult(score, 0, conf, f"s{score}"))


def test_combine_weighted_mean() -> None:
    c = scoring.combine([ws(80, 1.0, weight=3), ws(20, 0.0, weight=1)])
    assert c.score == 65.0
    assert c.confidence == 0.75
    assert c.used == [True, True]
    assert c.basis == "s80 | s20"


def test_combine_skips_sources_without_data() -> None:
    c = scoring.combine([ws(None, 0), ws(50, 0.5)])
    assert c.score == 50.0 and c.used == [False, True]


def test_combine_fallback_only_without_other_data() -> None:
    c = scoring.combine([ws(60, 0.5), ws(10, 0.3, fallback=True)])
    assert c.score == 60.0 and c.used == [True, False]
    c = scoring.combine([ws(None, 0), ws(10, 0.3, fallback=True)])
    assert c.score == 10.0 and c.used == [False, True]


def test_combine_no_data_is_none() -> None:
    c = scoring.combine([ws(None, 0), ws(None, 0, fallback=True)])
    assert c.score is None and c.confidence == 0 and c.basis == "no data yet"
    assert scoring.combine([]).score is None


def test_rank_strengths_and_weaknesses() -> None:
    scores: list[tuple[str, float | None]] = [
        ("a", 10),
        ("b", 90),
        ("c", None),
        ("d", 50),
        ("e", 70),
        ("f", 30),
    ]
    strengths, weaknesses = scoring.rank(scores)
    assert strengths == ["b", "e"]
    assert weaknesses == ["a", "f"]


def test_rank_few_axes_strengths_win_middle() -> None:
    assert scoring.rank([("a", 1), ("b", 2), ("c", 3)]) == (["c", "b"], ["a"])
    assert scoring.rank([("a", 1), ("b", 2), ("c", 3), ("d", 4)]) == (["d", "c"], ["a", "b"])
    assert scoring.rank([("a", None)]) == ([], [])
    s, w = scoring.rank([("a", 5), ("b", 5), ("c", 5)])
    assert set(s).isdisjoint(w) and len(s) + len(w) == 3


def test_combine_uses_exact_per_source_values_not_rounded_ones() -> None:
    """5/40 and 19/40 attempts: confidences 0.125 and 0.475, mean 0.30.
    Combining the rounded 0.12 and 0.47 would give 0.29."""
    a = scoring.score_track_practice("x", 2, 5)
    b = scoring.score_track_practice("y", 8, 19)
    assert (a.confidence, b.confidence) == (0.12, 0.47)  # displayed, rounded
    c = scoring.combine(
        [scoring.WeightedSource(1.0, False, a), scoring.WeightedSource(1.0, False, b)]
    )
    assert c.confidence == 0.3
    assert c.score == round((40 + 8 / 19 * 100) / 2, 1)  # exact 42.105…, not the rounded 42.1
    # a result built without raw values (e.g. by hand) still combines
    plain = scoring.SourceResult(score=10.0, n=1, confidence=0.5, basis="b")
    assert scoring.combine([scoring.WeightedSource(1.0, False, plain)]).score == 10.0
