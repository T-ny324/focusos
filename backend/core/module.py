"""The module contract. Every feature module exposes a `MODULE: ModuleSpec` from its __init__."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter
from sqlalchemy.orm import Session

from backend.core.events import EventBus

SeedHook = Callable[[Session, dict[str, Any]], int]
"""Receives a DB session and the module's section of the seed YAML; returns rows inserted."""


@dataclass
class ModuleSpec:
    name: str
    router: APIRouter
    milestone: str  # e.g. "M1" — when the module becomes functional
    register_events: Callable[[EventBus], None] | None = None
    seed: SeedHook | None = None
    seed_key: str | None = None  # key in seed/*.yaml, defaults to name
    implemented: bool = False
    tags: list[str] = field(default_factory=list)


def add_status_route(router: APIRouter, name: str, milestone: str, implemented: bool) -> None:
    """Every module answers GET /api/<name>/_status so the shell can show what exists yet."""

    @router.get("/_status", tags=[name], summary=f"{name} module status")
    def _status() -> dict[str, Any]:
        return {"module": name, "milestone": milestone, "implemented": implemented}
