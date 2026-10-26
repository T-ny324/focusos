"""Topic-tag normalisation: tags are stored lower-case, kebab-case, de-duplicated (README)."""

from __future__ import annotations

import re

_SEPARATORS = re.compile(r"[\s_]+")
_DISALLOWED = re.compile(r"[^a-z0-9-]")
_REPEATED_HYPHENS = re.compile(r"-{2,}")


def normalise_topic(raw: str) -> str:
    """Lower-case, trim, spaces/underscores -> hyphens, drop anything outside [a-z0-9-], collapse
    repeated hyphens, then trim hyphens at the ends. Returns "" when nothing survives.

    Disallowed characters are removed *before* hyphens are collapsed so "dp / graphs" becomes
    "dp-graphs" rather than "dp--graphs".
    """
    value = _SEPARATORS.sub("-", raw.strip().lower())
    value = _DISALLOWED.sub("", value)
    value = _REPEATED_HYPHENS.sub("-", value)
    return value.strip("-")


def normalise_topics(raw: list[str]) -> list[str]:
    """`normalise_topic` each tag, drop empties, de-duplicate keeping the first occurrence."""
    seen: set[str] = set()
    out: list[str] = []
    for item in raw:
        topic = normalise_topic(item)
        if topic and topic not in seen:
            seen.add(topic)
            out.append(topic)
    return out
