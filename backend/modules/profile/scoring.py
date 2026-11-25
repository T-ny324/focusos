"""Pure scoring functions for the stats radar (no DB, no clock). Contract: README "Stats radar".

Every `score_*` function returns a `SourceResult`; `combine` folds the per-source results of one
attribute into an axis; `rank` picks strengths and weaknesses.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from backend.modules.profile.schemas import (
    DEFAULT_PRACTICE_WINDOW_DAYS,
    FULL_CONFIDENCE_ATTEMPTS,
    FULL_CONFIDENCE_ITEMS,
    SELF_RATING_CONFIDENCE,
)

MAX_LEVEL = 4
NO_DATA_BASIS = "no data yet"
BASIS_MAX_LEN = 300


@dataclass(frozen=True)
class SourceResult:
    """`score`/`confidence` are rounded for display; `combine` uses the exact values so an
    attribute is never double-rounded."""

    score: float | None
    n: int
    confidence: float
    basis: str
    raw_score: float | None = None
    raw_confidence: float | None = None

    @property
    def exact_score(self) -> float | None:
        return self.score if self.raw_score is None else self.raw_score

    @property
    def exact_confidence(self) -> float:
        return self.confidence if self.raw_confidence is None else self.raw_confidence


@dataclass(frozen=True)
class TopicStat:
    """What the radar needs from a tutor mastery row (`track` = the learning track's slug)."""

    track: str
    topic: str
    level: int
    last_seen: str | None
    attempts: int


@dataclass(frozen=True)
class WeightedSource:
    weight: float
    fallback: bool
    result: SourceResult


@dataclass(frozen=True)
class Combined:
    score: float | None
    confidence: float
    basis: str
    used: list[bool]


def _no_data(basis: str) -> SourceResult:
    return SourceResult(score=None, n=0, confidence=0.0, basis=basis)


def _starts(name: str, prefix: str | None) -> bool:
    return bool(prefix) and name.lower().startswith((prefix or "").lower())


def score_tutor_track(
    topics: Sequence[TopicStat],
    track: str,
    topic_prefix: str | None = None,
    exclude_prefix: str | None = None,
) -> SourceResult:
    """mean(level)/4 over the track's *seen* topics (level > 0 or last_seen set); confidence
    min(1, n/40). `topics` holds only active topics of active tracks, so an archived track
    scores as no data."""
    chosen = [
        t
        for t in topics
        if t.track.lower() == track.lower()
        and (not topic_prefix or _starts(t.topic, topic_prefix))
        and not (exclude_prefix and _starts(t.topic, exclude_prefix))
    ]
    seen = [t for t in chosen if t.level > 0 or t.last_seen]
    if not seen:
        return _no_data(f"{track}: no topics seen yet ({len(chosen)} topics)")
    mean_level = sum(t.level for t in seen) / len(seen)
    attempts = sum(t.attempts for t in seen)
    raw_score = mean_level / MAX_LEVEL * 100
    raw_conf = min(1.0, attempts / FULL_CONFIDENCE_ATTEMPTS)
    return SourceResult(
        score=round(raw_score, 1),
        n=attempts,
        confidence=round(raw_conf, 2),
        basis=(
            f"{track}: {len(seen)}/{len(chosen)} topics seen, mean {mean_level:.1f}/{MAX_LEVEL}; "
            f"{attempts} attempts"
        ),
        raw_score=raw_score,
        raw_confidence=raw_conf,
    )


def score_track_practice(
    ref: str, solved: int, attempts: int, window_days: int | None = None
) -> SourceResult:
    """solved / attempts × 100 (hints are not solved); confidence min(1, attempts/40)."""
    window = window_days or DEFAULT_PRACTICE_WINDOW_DAYS
    if attempts <= 0:
        return _no_data(f"{ref}: no questions in {window} d")
    pct = solved / attempts * 100
    raw_conf = min(1.0, attempts / FULL_CONFIDENCE_ATTEMPTS)
    return SourceResult(
        score=round(pct, 1),
        n=attempts,
        confidence=round(raw_conf, 2),
        basis=f"{ref}: {solved}/{attempts} solved in {window} d ({pct:.0f}%)",
        raw_score=pct,
        raw_confidence=raw_conf,
    )


def score_track_progress(ref: str, progress: Sequence[int], done: int) -> SourceResult:
    """Mean progress_pct over the track's items (done items count 100); confidence min(1, n/5)."""
    n = len(progress)
    if n == 0:
        return _no_data(f"{ref}: no curriculum items")
    mean = sum(progress) / n
    raw_conf = min(1.0, n / FULL_CONFIDENCE_ITEMS)
    return SourceResult(
        score=round(mean, 1),
        n=n,
        confidence=round(raw_conf, 2),
        basis=f"{ref}: {done}/{n} items done, mean {mean:.0f}%",
        raw_score=mean,
        raw_confidence=raw_conf,
    )


def unknown_track(ref: str) -> SourceResult:
    return _no_data(f"track '{ref}' not found")


def score_self_rating(value: float | None, value_day: str | None) -> SourceResult:
    if value is None:
        return _no_data("self-rating not set")
    when = f" on {value_day}" if value_day else ""
    return SourceResult(
        score=round(float(value), 1),
        n=0,
        confidence=SELF_RATING_CONFIDENCE,
        basis=f"self-rated {value:g}/100{when}",
    )


def combine(sources: Sequence[WeightedSource]) -> Combined:
    """Weighted mean over sources with data; fallbacks only when no non-fallback has data."""
    with_data = [i for i, s in enumerate(sources) if s.result.score is not None]
    primary = [i for i in with_data if not sources[i].fallback]
    chosen = primary or [i for i in with_data if sources[i].fallback]
    used = [i in chosen for i in range(len(sources))]
    if not chosen:
        return Combined(score=None, confidence=0.0, basis=NO_DATA_BASIS, used=used)
    total = sum(sources[i].weight for i in chosen)
    score = sum(sources[i].weight * (sources[i].result.exact_score or 0.0) for i in chosen) / total
    conf = sum(sources[i].weight * sources[i].result.exact_confidence for i in chosen) / total
    basis = " | ".join(sources[i].result.basis for i in chosen)
    if len(basis) > BASIS_MAX_LEN:
        basis = basis[: BASIS_MAX_LEN - 1] + "…"
    return Combined(score=round(score, 1), confidence=round(conf, 2), basis=basis, used=used)


def rank(scores: Sequence[tuple[str, float | None]]) -> tuple[list[str], list[str]]:
    """(strengths, weaknesses): top 2 then bottom 2 of the remaining keys among axes with data.
    Strengths are picked first, so they win the middle when there are few scored axes."""
    scored: list[tuple[str, float]] = [(key, s) for key, s in scores if s is not None]
    order = sorted(range(len(scored)), key=lambda i: (-scored[i][1], i))
    strengths = order[:2]
    rest = [i for i in order if i not in strengths]
    weaknesses = sorted(rest, key=lambda i: (scored[i][1], i))[:2]
    return [scored[i][0] for i in strengths], [scored[i][0] for i in weaknesses]
