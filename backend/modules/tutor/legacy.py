"""Legacy area → learning-track mapping, used by the `tutor_tracks` migration (2026-11-25).

Before learning tracks existed, topics lived in four fixed areas (Prob, Stats, Fin, Code) and
groups inside an area were told apart by a name prefix ("ML: Training loop"). The migration
turns each group into a track and strips the prefix. The rules live here, not in the migration
file, so they are unit-tested and so `downgrade` can put the prefixes back.
"""

from __future__ import annotations

from dataclasses import dataclass

LEGACY_AREAS: tuple[str, ...] = ("Prob", "Stats", "Fin", "Code")
PLAN_TRACK_BY_AREA: dict[str, str] = {
    "Prob": "probability",
    "Stats": "probability",
    "Fin": "brainteasers",
    "Code": "leetcode",
}


@dataclass(frozen=True)
class LegacyTrack:
    slug: str
    name: str
    area: str
    """The legacy area whose topics this track takes (unprefixed rules only match this area)."""
    prefix: str | None
    """Topic-name prefix that selects this track, in any area; None = the area's plain topics."""
    plan_track_key: str | None
    """Priority track (`tracks.key`) day plans and the practice mirror file this work under."""
    status: str = "active"
    description: str | None = None


LEGACY_TRACKS: tuple[LegacyTrack, ...] = (
    LegacyTrack("leetcode-neetcode-150", "LeetCode (NeetCode 150)", "Code", None, "leetcode"),
    LegacyTrack(
        "ml-from-scratch-numpy", "ML from scratch (NumPy)", "Stats", "Scratch:", "ml_pipelines"
    ),
    LegacyTrack("ml-frameworks-pytorch", "ML frameworks (PyTorch)", "Code", "ML:", "ml_pipelines"),
    LegacyTrack("cuda-gpu-kernels", "CUDA & GPU kernels", "Code", "CUDA:", "ml_pipelines"),
    LegacyTrack("agentic-ai", "Agentic AI", "Code", "Agents:", "agentic_ai"),
    LegacyTrack(
        "c-prinz-prinz",
        "C++ (Prinz & Prinz)",
        "Code",
        "C++:",
        "leetcode",
        description="Working through Kirch-Prinz & Prinz, A Complete Guide to Programming in C++",
    ),
    LegacyTrack(
        "probability-quant", "Probability (quant)", "Prob", None, "probability", "archived"
    ),
    LegacyTrack("quant-finance", "Quant finance", "Fin", None, "brainteasers", "archived"),
)
"""Order = sort order of the migrated tracks."""


def fallback_track(area: str) -> LegacyTrack:
    """Where a topic goes when no rule matches: one catch-all track per legacy area."""
    return LegacyTrack(
        slug=f"legacy-{area.lower()}",
        name=f"{area} (legacy)",
        area=area,
        prefix=None,
        plan_track_key=PLAN_TRACK_BY_AREA.get(area),
    )


def strip_prefix(name: str, prefix: str | None) -> str:
    if prefix and name.lower().startswith(prefix.lower()):
        return name[len(prefix) :].strip()
    return name.strip()


def classify(area: str, name: str) -> tuple[LegacyTrack, str]:
    """(track, new topic name) for a legacy topic: prefixed rules first (the prefix decides, in
    any area), then the area's unprefixed rule, else the area's fallback track."""
    for track in LEGACY_TRACKS:
        if track.prefix and name.lower().startswith(track.prefix.lower()):
            return track, strip_prefix(name, track.prefix)
    for track in LEGACY_TRACKS:
        if track.prefix is None and track.area == area:
            return track, name.strip()
    return fallback_track(area), name.strip()


def legacy_area_for(track_slug: str) -> str:
    """The area a migrated track's topics came from (downgrade); unknown tracks count as Code."""
    for track in LEGACY_TRACKS:
        if track.slug == track_slug:
            return track.area
    if track_slug.startswith("legacy-"):
        area = track_slug.removeprefix("legacy-").capitalize()
        return area if area in LEGACY_AREAS else "Code"
    return "Code"


def legacy_name_for(track_slug: str, name: str) -> str:
    """The prefixed topic name a migrated track's topic had (downgrade)."""
    for track in LEGACY_TRACKS:
        if track.slug == track_slug and track.prefix:
            return f"{track.prefix} {name}"
    return name
