"""Pure progress maths for learning tracks (no DB, no clock). Contract: README "Progress".

A topic contributes min(1, level / target_level); a track is the mean of its *active* topics'
contributions, as a percentage; the overall figure is the weight-weighted mean of the active
tracks that have a progress value. A track with no active topics has no progress (None) and is
left out of the overall figure, never counted as 0 %.
"""

from __future__ import annotations

from collections.abc import Sequence


def topic_term(level: int, target_level: int) -> float:
    """The capped fraction of the target a topic has reached (0.0–1.0)."""
    target = max(1, int(target_level))
    return min(1.0, max(0, int(level)) / target)


def track_progress(levels: Sequence[int], target_level: int) -> float | None:
    """Percentage 0–100 over the given topic levels; None when there are no topics."""
    if not levels:
        return None
    return 100.0 * sum(topic_term(lvl, target_level) for lvl in levels) / len(levels)


def overall_progress(tracks: Sequence[tuple[float | None, float]]) -> float | None:
    """Weighted mean of (progress, weight) pairs, skipping tracks without progress or with a
    non-positive weight; None when nothing counts."""
    counted = [(p, w) for p, w in tracks if p is not None and w > 0]
    if not counted:
        return None
    total = sum(w for _, w in counted)
    return sum(p * w for p, w in counted) / total


def mean_level(levels: Sequence[int]) -> float | None:
    return sum(levels) / len(levels) if levels else None
