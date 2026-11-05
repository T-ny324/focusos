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


def cmd_tutor_import(path: str) -> int:
    """Import a tutoring session from JSON (fallback when the MCP server is unavailable).
    The file holds one session object with an `attempts` array using the log_attempt fields."""
    import json

    from backend.modules.tutor import schemas as tutor_schemas
    from backend.modules.tutor.service import TutorService

    with open(path, encoding="utf-8") as fh:
        payload = json.load(fh)
    data = tutor_schemas.SessionImport.model_validate(payload)
    init_db()
    with session_factory()() as session:
        out = TutorService(session).import_session(data)
    summary = out.summary
    if summary is None:
        print(f"imported session {out.id} ({out.mode}) with no summary")
    else:
        print(
            f"imported session {out.id} ({out.mode}): {summary.attempts} attempts, "
            f"score {summary.score}, avg hint rung {summary.avg_hint_rung}"
        )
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
    imp = sub.add_parser("tutor-import", help="import a tutoring session from a JSON file")
    imp.add_argument("path", help="path to import_session.json")
    args = parser.parse_args(argv)
    if args.command == "tutor-import":
        return cmd_tutor_import(args.path)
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
