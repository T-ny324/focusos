"""Composition root: the only place that knows every module. Core never imports this."""

from __future__ import annotations

from backend.core.module import ModuleSpec

MODULE_NAMES: tuple[str, ...] = (
    "habits",
    "sessions",
    "practice",
    "tracks",
    "braingym",
    "applications",
    "planner",
    "review",
    "profile",
    "agents",
    "tutor",
)


def load_modules() -> list[ModuleSpec]:
    from backend.modules import (
        agents,
        applications,
        braingym,
        habits,
        planner,
        practice,
        profile,
        review,
        sessions,
        tracks,
        tutor,
    )

    specs: list[ModuleSpec] = [
        habits.MODULE,
        sessions.MODULE,
        practice.MODULE,
        tracks.MODULE,
        braingym.MODULE,
        applications.MODULE,
        planner.MODULE,
        review.MODULE,
        profile.MODULE,
        agents.MODULE,
        tutor.MODULE,
    ]
    assert tuple(s.name for s in specs) == MODULE_NAMES
    return specs
