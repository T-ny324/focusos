"""Background runner for event-triggered agent jobs.

One lazily started daemon thread drains a queue of (agent, context). Each job opens its own
session and goes through `AgentsService.run`, so it is logged like a manual run. Nothing here
raises: an event handler must never break the request that published the event. In the test
environment jobs run inline so tests are deterministic.
"""

from __future__ import annotations

import logging
import queue
import threading

from backend.core.db import session_factory
from backend.core.settings import get_settings
from backend.core.types import AgentName
from backend.modules.agents import schemas
from backend.modules.agents.service import AgentsService

logger = logging.getLogger(__name__)

Job = tuple[AgentName, schemas.AgentContext]


def run_job(agent: AgentName, ctx: schemas.AgentContext) -> schemas.AgentRunOut | None:
    """Run one agent in its own session. Returns None (and logs) on any failure."""
    session = session_factory()()
    try:
        return AgentsService(session).run(schemas.RunRequest(agent=agent, context=ctx))
    except Exception:
        logger.exception("agent job %s failed for %s", agent.value, ctx.model_dump(mode="json"))
        return None
    finally:
        session.close()


class AgentWorker:
    def __init__(self) -> None:
        self._queue: queue.Queue[Job] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._idle = threading.Condition()
        self._pending = 0

    def enqueue(self, agent: AgentName, ctx: schemas.AgentContext) -> None:
        """Queue a job; in `env == "test"` it runs right here, synchronously."""
        if get_settings().env == "test":
            run_job(agent, ctx)
            return
        with self._idle:
            self._pending += 1
        self._ensure_thread()
        self._queue.put((agent, ctx))

    def pending(self) -> int:
        with self._idle:
            return self._pending

    def wait_idle(self, timeout: float = 5.0) -> bool:
        """Block until the queue is drained (tests). False on timeout."""
        with self._idle:
            return self._idle.wait_for(lambda: self._pending == 0, timeout=timeout)

    def _ensure_thread(self) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._loop, name="agents-worker", daemon=True
                )
                self._thread.start()

    def _loop(self) -> None:
        while True:
            agent, ctx = self._queue.get()
            try:
                run_job(agent, ctx)
            except Exception:  # run_job never raises; belt and braces for the thread
                logger.exception("agents worker: unexpected failure")
            finally:
                with self._idle:
                    self._pending -= 1
                    self._idle.notify_all()
                self._queue.task_done()


worker = AgentWorker()
"""Process-wide worker; `events.py` feeds it."""
