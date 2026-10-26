"""Seed loader. Reads seed/*.yaml and hands each section to the owning module's seed hook.

Idempotent: hooks insert what is missing and never overwrite user edits.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.orm import Session

from backend.core.module import ModuleSpec
from backend.core.prefs import PrefsService
from backend.core.settings import get_settings

logger = logging.getLogger(__name__)


def load_seed_files(seed_dir: Path | None = None) -> dict[str, Any]:
    seed_dir = seed_dir or get_settings().seed_dir
    data: dict[str, Any] = {}
    if not seed_dir.exists():
        return data
    for path in sorted(seed_dir.glob("*.yaml")):
        with path.open("r", encoding="utf-8") as fh:
            loaded = yaml.safe_load(fh) or {}
        if not isinstance(loaded, dict):
            raise ValueError(f"{path} must contain a mapping at top level")
        data.update(loaded)
    return data


def run_seed(
    session: Session, modules: list[ModuleSpec], *, seed_dir: Path | None = None
) -> dict[str, int]:
    """Returns {section: rows_inserted}."""
    data = load_seed_files(seed_dir)
    results: dict[str, int] = {}
    prefs = data.get("prefs")
    if isinstance(prefs, dict):
        results["prefs"] = PrefsService(session).seed(prefs)
    for spec in modules:
        if spec.seed is None:
            continue
        key = spec.seed_key or spec.name
        section = data.get(key)
        if section is None:
            continue
        if not isinstance(section, dict):
            section = {"items": section}
        results[key] = spec.seed(session, section)
    logger.info("seed: %s", results)
    return results
