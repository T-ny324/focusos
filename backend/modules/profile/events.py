"""Event handlers for profile: stats-radar auto snapshots. Handlers never raise."""

from __future__ import annotations

import logging

from backend.core.db import session_factory
from backend.core.domain_events import DayShutdown, TutorSessionEnded
from backend.core.events import EventBus
from backend.modules.profile.enums import SnapshotTrigger
from backend.modules.profile.service import ProfileService

logger = logging.getLogger(__name__)


def on_day_shutdown(event: DayShutdown) -> None:
    try:
        with session_factory()() as session:
            ProfileService(session).auto_snapshot(SnapshotTrigger.WEEKLY, event.day_key)
    except Exception:
        logger.exception("profile: weekly stats snapshot failed for %s", event.day_key)


def on_tutor_session_ended(event: TutorSessionEnded) -> None:
    if event.attempts < 1:
        return
    try:
        with session_factory()() as session:
            ProfileService(session).auto_snapshot(SnapshotTrigger.TUTOR_SESSION, event.day_key)
    except Exception:
        logger.exception("profile: tutor-session stats snapshot failed for %s", event.day_key)


def register_events(bus: EventBus) -> None:
    bus.subscribe(DayShutdown, on_day_shutdown)
    bus.subscribe(TutorSessionEnded, on_tutor_session_ended)
