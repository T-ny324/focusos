"""Maintenance commands: `uv run python -m backend.cli <command>`."""

from __future__ import annotations

import argparse
import sys

from backend.core import backup
from backend.core.db import init_db, session_factory
from backend.core.seed import run_seed
from backend.core.settings import get_settings


def cmd_seed() -> int:
    from backend.modules.registry import load_modules

    init_db()
    with session_factory()() as session:
        results = run_seed(session, load_modules())
    for key, inserted in results.items():
        print(f"{key}: {inserted} inserted")
    return 0


def cmd_backup() -> int:
    path = backup.backup_now()
    print(path if path else "nothing to back up (database file not found)")
    return 0


def cmd_backups() -> int:
    for path in backup.list_backups():
        print(path)
    return 0


def cmd_migrate() -> int:
    from backend.main import run_migrations

    run_migrations(get_settings())
    print("migrations applied")
    return 0


def cmd_info() -> int:
    s = get_settings()
    print(f"env={s.env} db={s.db_url} tz={s.timezone} rollover={s.day_rollover_hour}:00")
    print(f"llm_provider={s.llm_provider} ollama_model={s.ollama_model}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="focusos")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("seed", "backup", "backups", "migrate", "info"):
        sub.add_parser(name)
    args = parser.parse_args(argv)
    handlers = {
        "seed": cmd_seed,
        "backup": cmd_backup,
        "backups": cmd_backups,
        "migrate": cmd_migrate,
        "info": cmd_info,
    }
    return handlers[args.command]()


if __name__ == "__main__":
    sys.exit(main())
