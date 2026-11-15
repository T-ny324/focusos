from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from backend.core.clock import day_key_for
from backend.modules.profile import schemas
from backend.modules.profile.enums import StatSourceKind
from backend.modules.profile.service import ProfileService


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def today(self) -> str:
        return day_key_for(self.now)

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    """Wednesday 2026-11-11 12:00 UTC; patched into the profile service only."""
    c = FakeClock(datetime(2026, 11, 11, 12, 0, tzinfo=UTC))
    monkeypatch.setattr("backend.modules.profile.service.now_utc", c)
    monkeypatch.setattr("backend.modules.profile.service.today_key", c.today)
    return c


def self_source(value: float | None) -> schemas.StatSourceIn:
    return schemas.StatSourceIn(kind=StatSourceKind.SELF_RATING, value=value)


@pytest.fixture
def make_attrs(db: Session) -> Callable[..., list[schemas.StatAttributeOut]]:
    """Create `n` self-rated attributes a1..an with values 10, 20, ... (None when value_step=0)."""

    def make(n: int = 3, *, base: float = 10) -> list[schemas.StatAttributeOut]:
        svc = ProfileService(db)
        return [
            svc.create_attribute(
                schemas.StatAttributeCreate(
                    key=f"a{i}",
                    name=f"Attr {i}",
                    sort_order=i,
                    sources=[self_source(base * i)],
                )
            )
            for i in range(1, n + 1)
        ]

    return make
