"""Event handlers: the triggers for event-driven agents. Handlers enqueue and never raise.

- BlockSkipped → CoachAgent next_action (block, reason, note).
- DayShutdown  → CoachAgent observation (day).
- WeeklyReviewCompleted → ReviewAgent: M4.
"""

from __future__ import annotations

import logging

from backend.core.domain_events import BlockSkipped, DayShutdown
from backend.core.events import EventBus
from backend.core.types import AgentName
from backend.modules.agents import schemas
from backend.modules.agents.worker import worker

logger = logging.getLogger(__name__)


def on_block_skipped(event: BlockSkipped) -> None:
    try:
        ctx = schemas.AgentContext(
            day_key=event.day_key,
            block_id=event.block_id,
            track_key=event.track_key,
            extra={
                "reason": event.reason.value,
                "note": event.note,
                "track_key": event.track_key,
                "planned_minutes": event.planned_minutes,
            },
        )
        worker.enqueue(AgentName.COACH, ctx)
    except Exception:
        logger.exception("agents: BlockSkipped handler failed for block %s", event.block_id)


def on_day_shutdown(event: DayShutdown) -> None:
    try:
        ctx = schemas.AgentContext(
            day_key=event.day_key, extra={"rating": event.rating, "lesson": event.lesson}
        )
        worker.enqueue(AgentName.COACH, ctx)
    except Exception:
        logger.exception("agents: DayShutdown handler failed for %s", event.day_key)


def register_events(bus: EventBus) -> None:
    bus.subscribe(BlockSkipped, on_block_skipped)
    bus.subscribe(DayShutdown, on_day_shutdown)
