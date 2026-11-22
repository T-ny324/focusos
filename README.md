# FocusOS

A local-first personal operating system for habits, deep work and self-knowledge. One user, one
machine: a FastAPI + SQLite backend bound to `127.0.0.1`, a React front end, no accounts, no cloud,
no telemetry.

It plans the day in blocks, times focus sessions, logs practice questions with spaced repetition,
tracks curricula, projects and job applications, runs morning and evening rituals, and builds a
profile of when and how you actually work. A Claude tutor can read and write the same data through
an MCP server.

Built from the spec in [BRIEF.md](BRIEF.md) with Claude Code. [CLAUDE.md](CLAUDE.md) is the living
architecture document and decisions log.

![The Today view: a running session, the day's plan with done, skipped and active blocks, habits and a coach suggestion](docs/screenshots/today.png)

*The Today view, shown with sample data.*

## Status

| Area | State |
|---|---|
| M0 skeleton, module contracts, seed loader | done |
| M1 daily use: habits, focus timer, practice log, tracks, planner, rituals, local LLM coach | done |
| M2 learning engine: SM-2 reviews, projects, applications, brain gym, rule-based draft plans | done |
| Day plans: chat-authored plans via MCP, Today timeline, carry-over | done |
| M3 self-knowledge: stats radar done; focus analytics, weekly review and export still open | partial |
| M4 agents: planner, review, profiler and curriculum agents; Anthropic backend | not started |

## Stack

- Backend: Python 3.12 (uv), FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, SQLite in WAL mode.
- Frontend: React 19, TypeScript (strict), Vite, Tailwind 4, TanStack Query, Recharts, Vitest.
- Tutor integration: the Python MCP SDK; the MCP server is a thin HTTP client of the running API.
- Optional local LLM coach via Ollama. The rule-based coach works with no model at all.

## Run it

Requires [uv](https://docs.astral.sh/uv/) and Node (developed on Node 25). uv fetches Python 3.12
itself.

```
make install   # uv sync, npm install, pre-commit hooks
make start     # build the front end and serve everything on http://127.0.0.1:8321
```

`make dev` runs the backend with reload plus the Vite dev server on port 5173. Migrations and the
seed load run at startup, so a fresh clone boots to a seeded, empty app. `make help` lists the rest.

Copy `.env.example` to `.env` to change the port, timezone, day rollover hour, backup policy or LLM
provider.

## Your data stays here

Everything lives in `data/` (the SQLite file, backups, server log), which is gitignored along with
`.env`. The server binds to localhost only. Backups run at startup, every 24 hours and on demand
(`make backup`), keeping the last 14.

The files under `seed/` are one person's starting priorities: tracks, habits, preferences, tutor
topics and stats attributes. Edit them before first boot or change everything later in the app; the
seed never overwrites an edit.

## Claude as tutor

`backend/mcp_server.py` exposes sessions, attempts, mastery, day plans, applications and the stats
radar as MCP tools for Claude Desktop. Setup, the tool list and the conventions the tutor follows
are in [docs/TUTOR_INTEGRATION.md](docs/TUTOR_INTEGRATION.md).

## Development

```
make check     # ruff, ruff format, mypy strict, pytest, module boundaries, eslint, prettier, tsc, vitest
```

Each backend module under `backend/modules/<name>/` owns its models, schemas, service, router,
README and tests. A module may import `backend.core` and other modules' `service.py` and
`schemas.py` only; `scripts/check_module_boundaries.py` enforces this. The frontend mirrors the
module list under `frontend/src/features/`.

The repo was built milestone by milestone with the subagent definitions in `.claude/agents/`; the
process and conventions are in CLAUDE.md.
