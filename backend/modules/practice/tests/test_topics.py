"""Topic normalisation rules (README "Rules": lower-case, kebab-case, de-duplicated)."""

from __future__ import annotations

import pytest

from backend.modules.practice.topics import normalise_topic, normalise_topics


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("DP", "dp"),
        ("  Two Pointers ", "two-pointers"),
        ("markov_chains", "markov-chains"),
        ("conditional  prob", "conditional-prob"),
        ("Dynamic_Programming 101", "dynamic-programming-101"),
        ("dp--graphs", "dp-graphs"),
        ("dp / graphs", "dp-graphs"),  # disallowed chars removed before hyphens collapse
        ("Bayes' theorem!", "bayes-theorem"),
        ("c++", "c"),
        ("über", "ber"),  # non-ascii is dropped, not transliterated
        ("-dp-", "dp"),
        ("---", ""),
        ("___", ""),
        ("", ""),
        ("   ", ""),
        ("two-pointers", "two-pointers"),  # already normalised is a fixed point
    ],
)
def test_normalise_topic(raw: str, expected: str) -> None:
    assert normalise_topic(raw) == expected
    assert normalise_topic(expected) == expected


def test_normalise_topics_dedupes_and_drops_empties() -> None:
    raw = ["DP", "dp", " dp ", "", "two pointers", "Two_Pointers", "!!", "   "]
    assert normalise_topics(raw) == ["dp", "two-pointers"]


def test_normalise_topics_preserves_first_occurrence_order() -> None:
    assert normalise_topics(["graphs", "dp", "graphs", "greedy", "dp"]) == [
        "graphs",
        "dp",
        "greedy",
    ]


def test_normalise_topics_empty() -> None:
    assert normalise_topics([]) == []
