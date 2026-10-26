# FocusOS — working notes for Claude (and future me)

Local-first personal operating system for habits, deep work and self-knowledge. Single user (Tony), runs on
`127.0.0.1` only, SQLite on disk, no accounts, no cloud, no telemetry. Full spec: `BRIEF.md`.
Approved plan: `~/.claude/plans/peaceful-crafting-clover.md`.

## Status
| Milestone | State | Notes |
|---|---|---|
| M0 skeleton & contracts | **done** | app boots, empty Today, `make check` green, seed loader |
| M1 daily-use MVP | **in progress** | Today, focus timer, habits, practice log, TradingInterview tracker, plan editor, rituals, Coach (Ollama) |
| M2 learning engine | — | SRS, curricula/projects, applications, brain gym, rule-based planner |
| M3 self-knowledge | — | profile analytics, weekly review, export |
| M4 agents | — | planner/review/profiler/curriculum agents, Anthropic backend |

## Commands
```
make install   # uv sync + npm install + pre-commit hooks
make dev       # backend :8321 (reload) + Vite :5173 (proxies /api)   → http://127.0.0.1:5173
make start     # build frontend, serve everything from FastAPI       → http://127.0.0.1:8321
make check     # ruff + ruff format + mypy + pytest + boundaries + eslint + prettier + tsc + vitest
make seed      # load seed/*.yaml (idempotent; never overwrites edits)
make backup    # data/backups/focusos-<ts>.db (keeps last 14); also runs at startup + every 24h
make migrate   # alembic upgrade head (also runs automatically at app startup)
make revision m="m1 tables"   # autogenerate a migration (integration step only)
scripts/focusos.command       # double-click: start server if needed, open browser
scripts/install-launchd.sh    # optional: run the server at login via launchd (after make build)
```
Python 3.12 via uv (`.python-version`). Node 25. API docs at `/api/docs`. Config via `FOCUSOS_*` env or `.env`
(see `.env.example`; `.env` is gitignored).

## Architecture
```
backend/
  main.py        app factory: /api/health, /api/modules, mounts /api/prefs + /api/<module>, serves frontend/dist
  cli.py         python -m backend.cli {seed,backup,backups,migrate,info}
  core/          settings · db (SQLAlchemy 2.0, WAL) · clock (04:00 rollover, Europe/London) · events (bus)
                 domain_events (contract) · types (enums) · prefs (key/value JSON + API) · module (ModuleSpec)
                 seed · backup
  modules/<name>/  models.py schemas.py service.py router.py README.md tests/   (+ __init__.py exposing MODULE)
  modules/registry.py   composition root — the only place that imports every module
  migrations/    alembic (render_as_batch for SQLite)
  tests/         cross-module + core tests; conftest provides in-memory DB fixtures
frontend/src/
  app/           Layout (sidebar, health), routes, nav (g-key shortcuts), HelpOverlay (?), queryClient
  lib/           api.ts (typed fetch), hotkeys.ts (registry + useHotkey), time.ts
  components/ui/ Button, Card, Kbd
  features/<module>/   one folder per backend module (+ today, settings)
seed/            tracks.yaml habits.yaml prefs.yaml
scripts/         dev.sh · focusos.command · check_module_boundaries.py
data/            (gitignored) focusos.db, backups/, server.log
```

### Module map
| module | owns | milestone | publishes | consumes |
|---|---|---|---|---|
| habits | habits, checks, streaks, never-miss-twice, heatmap | M1 | HabitChecked/Unchecked | — |
| sessions | focus timer, pause, distraction log, ratings | M1 | SessionStarted/Completed, DistractionLogged | — |
| practice | question log, topic stats, SRS (M2) | M1/M2 | QuestionLogged, ReviewItemReviewed | — |
| tracks | tracks (seeded), curriculum items (TradingInterview), projects (M2) | M0/M1/M2 | CurriculumItemUpdated, ProjectLogged | — |
| braingym | cube timer + algorithms, chess log | M2 | CubeSolveLogged, ChessEntryLogged | — |
| applications | job pipeline | M2 | ApplicationUpdated | — |
| planner | day plan, blocks, start/skip/smallest-action, MVD, draft generator (M2) | M1/M2 | PlanCreated, Block* | SessionCompleted |
| review | morning plan, shutdown, weekly review (M3) | M1/M3 | MorningPlanDone, DayShutdown, WeeklyReviewCompleted | — |
| profile | analytics, best hours, operating manual | M0 (best_hours default) / M3 | — | Session/Question/Habit/Block/DayShutdown |
| agents | LLM providers, agents, proposals, run log | M1 (Coach, none+ollama) / M4 | ProposalDecided | BlockSkipped, DayShutdown |

### Module boundaries (enforced by `scripts/check_module_boundaries.py`, part of `make check`)
- A module imports only `backend.core.*` and other modules' `service` / `schemas`. Never `models`, `router`.
- `backend/core` never imports `backend.modules`. `registry.py`, `main.py`, `cli.py`, migrations and tests
  are composition roots and may import anything.
- Dependency direction: leaf modules (habits, sessions, practice, tracks, braingym, applications) import no
  other module. planner, review, profile, agents are consumers. `sessions.plan_block_id` is an opaque int.
- Services publish events **after** `session.commit()`. Handlers open their own session; a failing handler
  is logged, never raised (see `core/events.py`).

## Conventions
**Backend.** SQLAlchemy 2.0 `Mapped[]` models; enums stored as their string values via `core.db.str_enum`;
timestamps use `core.db.UTCDateTime` (never bare `DateTime`: SQLite would hand back naive values) and are
created with `core.clock.now_utc()`; every row that belongs to a day carries `day_key` (computed with
`core.clock.day_key_for` at write time). Routers take `session: core.db.SessionDep`.
`backend/tests/test_migrations.py` fails if models and migrations diverge — regenerate with `make revision`. Pydantic v2 schemas with `from_attributes=True` for outputs.
Services take a `Session` and return ORM rows or schemas; routers are thin. 404 → `HTTPException`,
state conflicts → 409. mypy strict, ruff (E,F,I,UP,B,SIM,N,W,RUF,T20), line length 100.
Tests next to the module in `tests/`; the fixtures in `backend/conftest.py` (`client`, `db`, in-memory DB,
clean event bus, test settings) apply to every test under `backend/`.

**Frontend.** React 19 + TS strict + Vite + Tailwind v4 (tokens in `src/index.css`, dark default) +
TanStack Query + React Router + Recharts. API types mirror `schemas.py` field-for-field (snake_case).
Query keys namespaced by feature; mutations invalidate `['today']` when today's numbers change.
Every primary action has a hotkey via `useHotkey` (shows in the `?` overlay); forms submit on Enter.
No `any`. Prettier: no semicolons, single quotes, width 100.
Feature layout: `features/<name>/<Name>Page.tsx` (the route component, already wired in `app/routes.tsx`),
`types.ts` (API types), `api.ts` (fetchers + query keys), `index.ts` (the feature's public exports).
Cross-feature imports go through `@/features/<name>` (its `index.ts`) only, mirroring the backend rule.
Shared primitives live in `components/ui/` (Button, Card, Kbd, Input, Textarea, Select, Segmented, Dialog,
RatingPicker, toast via `useToast`). Hotkeys that must work on every page are mounted by
`app/GlobalActions.tsx`, which imports them from feature `index.ts` files.

**Friction budgets (BRIEF §7)** — morning plan < 2 min · start a block < 5 s · log a question < 20 s ·
shutdown < 3 min. Design every form to meet these: remembered defaults, autocomplete, digit/letter keys.

**Honest over motivating.** No XP/badges/confetti. Show real numbers and real skip reasons.

## Build process (BRIEF §8)
Subagent definitions live in `.claude/agents/`: `backend-module-builder`, `frontend-feature-builder`,
`integration-engineer`, `reviewer`, all pinned to `model: sonnet`. If a session was started outside the
repo those names are not loaded; then use `general-purpose` and pass `model: "sonnet"` on every Agent
call. Per milestone: builders in parallel on disjoint paths → main agent
commits each module → integration-engineer (one migration per milestone, shared files, integration tests)
→ reviewer (read-only, fresh context) → fixes → `make check` green → update this file → commit → stop and
report to Tony. Builders never edit `pyproject.toml`, `package.json`, `backend/core`, migrations or
another module; they list such needs under "Needs from integration".

### Milestone build waves (M1 pattern)
1. Backend wave 1, in parallel: leaf modules (habits, sessions, practice, tracks, review).
2. Backend wave 2 (planner, agents — they call wave-1 services) in parallel with frontend wave 1
   (focus, habits, practice, tracks, review, settings).
3. Frontend wave 2 (today, planner, agents) — they compose wave-1 features.
4. integration-engineer → reviewer → fixes → `make check` → commit → report.

## Decisions log
- 2026-10-26 **SQLAlchemy 2.0 + Pydantic v2, not SQLModel** — strict mypy support and no lag behind Pydantic.
- 2026-10-26 **Python 3.12 via uv-managed interpreter** (system has 3.13/3.14 only); `uv` installed via Homebrew.
- 2026-10-26 **Extra `braingym` module** so `tracks` stays about curricula/projects.
- 2026-10-26 **TradingInterview tracker = curriculum items** (`kind=module`) on the `tradinginterview` track; manual logging only.
- 2026-10-26 **One Alembic migration per milestone**, generated by the integration step; builders only write models.
  App runs `alembic upgrade head` on startup so Tony never runs migrations by hand.
- 2026-10-26 **Day rollover 04:00 Europe/London**; timestamps stored UTC; `day_key` written at insert time.
- 2026-10-26 **Ollama from M1** (`llama3.2` present locally) for the CoachAgent; `none` provider is always the baseline.
- 2026-10-26 **Ports** 8321 (API/prod) and 5173 (Vite dev). **Seeded budgets** 480 min weekdays / 240 weekends.
- 2026-10-26 **Hotkeys are tab-global**, not OS-global; `POST /api/sessions/current/distractions` exists for Raycast/Shortcuts.
- 2026-10-26 **Prefs live in core** (`core/prefs.py`) because every module reads them; it is the one table core owns.
- 2026-10-26 **Today page composes per-module queries** (no aggregator endpoint) to keep modules decoupled.
- 2026-10-26 **`UTCDateTime` TypeDecorator** for all timestamps (SQLite has no tz-aware column type); migrations
  render it as plain `sa.DateTime(timezone=True)` via `render_item` in `migrations/env.py`.
- 2026-10-26 **uv installed with the standalone installer** (`~/.local/bin/uv`); Homebrew's download stalled twice.
