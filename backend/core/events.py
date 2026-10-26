"""In-process synchronous event bus.

Conventions:
- Services publish *after* committing their transaction.
- Handlers open their own DB session if they need one (`session_factory()()`).
- A failing handler is logged and never breaks the originating request.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, TypeVar

from backend.core.clock import now_utc

logger = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class DomainEvent:
    occurred_at: datetime = field(default_factory=now_utc)

    @property
    def name(self) -> str:
        return type(self).__name__


E = TypeVar("E", bound=DomainEvent)
Handler = Callable[[Any], None]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[type[DomainEvent], list[Handler]] = defaultdict(list)
        self.published: list[DomainEvent] = []  # last N, for debugging/tests
        self.keep_history = 200

    def subscribe(self, event_type: type[E], handler: Callable[[E], None]) -> None:
        if handler not in self._handlers[event_type]:
            self._handlers[event_type].append(handler)

    def unsubscribe(self, event_type: type[E], handler: Callable[[E], None]) -> None:
        if handler in self._handlers.get(event_type, []):
            self._handlers[event_type].remove(handler)

    def publish(self, event: DomainEvent) -> int:
        """Dispatch to handlers of the event's class and its bases. Returns the handler count."""
        self.published.append(event)
        if len(self.published) > self.keep_history:
            del self.published[: -self.keep_history]
        delivered = 0
        for etype in type(event).__mro__:
            if not (isinstance(etype, type) and issubclass(etype, DomainEvent)):
                continue
            for handler in list(self._handlers.get(etype, [])):
                try:
                    handler(event)
                    delivered += 1
                except Exception:
                    logger.exception("event handler %r failed for %s", handler, event.name)
        return delivered

    def handlers_for(self, event_type: type[DomainEvent]) -> list[Handler]:
        return list(self._handlers.get(event_type, []))

    def clear(self) -> None:
        self._handlers.clear()
        self.published.clear()


bus = EventBus()
"""Process-wide bus. Modules subscribe in their `register_events(bus)` hook."""
