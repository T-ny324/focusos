"""Agents test helpers. Shared fixtures (`client`, `db`, clean bus) live in backend/conftest.py.

Planner is built in parallel, so every test that touches it goes through `FakePlanner`
(`fake_planner` fixture patches it into the coach and the service). `FakeProvider` is a scripted
LLM; `use_provider` makes the service factory hand it out (router + worker paths).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, time

import pytest

from backend.core.types import BlockKind, BlockStatus, PlanSource, PlanStatus, SkipReason
from backend.modules.agents import schemas
from backend.modules.agents import service as service_module
from backend.modules.agents.agents import coach as coach_module
from backend.modules.agents.providers.base import ProviderError
from backend.modules.planner import schemas as planner_schemas

DAY = "2026-10-26"
STAMP = datetime(2026, 10, 26, 12, tzinfo=UTC)
ACTION = "Read Harris ch.3 and do exercises 1-4"


def make_block(
    block_id: int = 1,
    *,
    plan_id: int = 1,
    order: int = 0,
    track_key: str = "fpga",
    action: str = ACTION,
    place: str | None = "desk",
    status: BlockStatus = BlockStatus.PLANNED,
    skip_reason: SkipReason | None = None,
    skip_note: str | None = None,
    planned_minutes: int = 50,
) -> planner_schemas.BlockOut:
    return planner_schemas.BlockOut(
        id=block_id,
        plan_id=plan_id,
        order=order,
        start_time=time(9, 0),
        end_time=time(9, 50),
        planned_minutes=planned_minutes,
        track_key=track_key,
        action=action,
        place=place,
        kind=BlockKind.FOCUS,
        preset=None,
        status=status,
        skip_reason=skip_reason,
        skip_note=skip_note,
        session_id=None,
        actual_minutes=None,
        review_item_ids=[],
        implementation_intention=f"At 09:00 I will {action} at {place}",
    )


def make_plan(
    blocks: list[planner_schemas.BlockOut], day_key: str = DAY
) -> planner_schemas.PlanOut:
    return planner_schemas.PlanOut(
        id=1,
        day_key=day_key,
        status=PlanStatus.ACTIVE,
        source=PlanSource.MANUAL,
        available_minutes=480,
        planned_minutes=sum(b.planned_minutes for b in blocks),
        blocks=blocks,
        created_at=STAMP,
        updated_at=STAMP,
    )


def make_stats(
    day_key: str = DAY,
    *,
    planned: int = 0,
    done: int = 0,
    partial: int = 0,
    skipped: int = 0,
    top_skip_reasons: list[tuple[SkipReason, int]] | None = None,
) -> planner_schemas.CompletionStats:
    return planner_schemas.CompletionStats(
        start=day_key,
        end=day_key,
        planned=planned,
        done=done,
        partial=partial,
        skipped=skipped,
        completion_rate=(done / planned) if planned else 0.0,
        planned_minutes=planned * 50,
        actual_minutes=done * 50,
        top_skip_reasons=top_skip_reasons or [],
    )


class FakePlanner:
    """Stands in for planner.service.PlannerService. Scripted through class attributes."""

    plan: planner_schemas.PlanOut | None = None
    stats: planner_schemas.CompletionStats | None = None
    calls: list[tuple[int, planner_schemas.SmallestNextAction]] = []
    fail_apply: Exception | None = None

    def __init__(self, session: object) -> None:
        self.session = session

    def get_plan(self, day_key: str | None = None) -> planner_schemas.PlanOut | None:
        return self.plan

    def completion_stats(self, start: str, end: str) -> planner_schemas.CompletionStats:
        return self.stats if self.stats is not None else make_stats(start)

    def smallest_next_action(
        self, block_id: int, data: planner_schemas.SmallestNextAction
    ) -> planner_schemas.BlockOut:
        if self.fail_apply is not None:
            raise self.fail_apply
        type(self).calls.append((block_id, data))
        return make_block(999, action=data.text, planned_minutes=data.minutes)


@pytest.fixture
def fake_planner(monkeypatch: pytest.MonkeyPatch) -> type[FakePlanner]:
    class _Planner(FakePlanner):
        plan: planner_schemas.PlanOut | None = None
        stats: planner_schemas.CompletionStats | None = None
        calls: list[tuple[int, planner_schemas.SmallestNextAction]] = []
        fail_apply: Exception | None = None

    monkeypatch.setattr(coach_module, "PlannerService", _Planner)
    monkeypatch.setattr(service_module, "PlannerService", _Planner)
    return _Planner


class FakeProvider:
    """Scripted LLM: each `complete` pops the next reply; an Exception reply is raised."""

    name = "fake"

    def __init__(
        self, *replies: str | Exception, available: bool = True, model: str | None = "fake-1"
    ) -> None:
        self.replies = list(replies)
        self._available = available
        self.model = model
        self.detail: str | None = None if available else "fake is down"
        self.calls: list[list[schemas.LLMMessage]] = []
        self.json_schemas: list[dict[str, object] | None] = []

    def available(self) -> bool:
        return self._available

    def complete(
        self, messages: list[schemas.LLMMessage], *, json_schema: dict[str, object] | None = None
    ) -> schemas.LLMResponse:
        self.calls.append(list(messages))
        self.json_schemas.append(json_schema)
        if not self.replies:
            raise ProviderError("fake: no scripted reply")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return schemas.LLMResponse(
            text=reply, model=self.model, provider=self.name, duration_ms=1, raw=None
        )


UseProvider = Callable[[FakeProvider], FakeProvider]


@pytest.fixture
def use_provider(monkeypatch: pytest.MonkeyPatch) -> UseProvider:
    """Make `AgentsService()` built without an explicit provider (router, worker) use this one."""

    def _use(provider: FakeProvider) -> FakeProvider:
        monkeypatch.setattr(service_module, "get_provider", lambda *_a, **_k: provider)
        return provider

    return _use
