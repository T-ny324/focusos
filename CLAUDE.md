# FocusOS — working notes for Claude (and future me)

Local-first personal operating system for habits, deep work and self-knowledge. Single user (Tony), runs on
`127.0.0.1` only, SQLite on disk, no accounts, no cloud, no telemetry. Full spec: `BRIEF.md`.
Approved plan: `~/.claude/plans/peaceful-crafting-clover.md`.

## Status
| Milestone | State | Notes |
|---|---|---|
| M0 skeleton & contracts | **done** | app boots, empty Today, `make check` green, seed loader |
| M1 daily-use MVP | **done** | 7 backend modules, 9 frontend features, reviewer findings fixed, `make check` green |
| M2 learning engine | **done** | SRS, projects, applications, brain gym, rule-based draft generator; reviewer findings fixed; migration `6a64642dae9e` |
| M3 self-knowledge | **stats radar done** (2026-11-15) | Profile → Stats radar + immutable snapshots shipped first (migration `b603b06f5df7`); focus analytics, weekly review, export still open |
| Day plans (chat ↔ planner) | **done** (2026-11-17) | Today view by date, `set_day_plan`/`get_day_plan`/`update_block`/`move_block`/`carry_over` MCP tools, tutor sessions linked to blocks; migrations `f9a28c4b6a93`, `3c7d1e5a9b42` (kind-first tracks) |
| Learning tracks (tutor) | **done** (2026-11-25) | editable `tutor_tracks` replace the Prob/Stats/Fin/Code areas; per-track + overall progress, archive/restore, Profile → Learning progress, Settings → Learning tracks, 8 new MCP tools; migration `7d2e4f1a9c03` |
| iPad / iPhone access | **done** (2026-12-13) | responsive + touch UI on every page, home-screen install, Tailscale `serve` → 127.0.0.1 (docs/REMOTE_ACCESS.md) |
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
scripts/setup-tailscale.sh    # serve it to your own iPad/iPhone over Tailscale HTTPS (--off undoes; docs/REMOTE_ACCESS.md)
uv run python -m backend.mcp_server            # MCP server for the Claude tutor (stdio; Claude Desktop launches it)
uv run python scripts/tutor_smoke.py           # MCP end-to-end smoke test on a scratch instance (:8399)
uv run python -m backend.cli tutor-import f.json   # import a tutoring session (docs/import_session.example.json)
```
Python 3.12 via uv (`.python-version`). Node 25. API docs at `/api/docs`. Config via `FOCUSOS_*` env or `.env`
(see `.env.example`; `.env` is gitignored).

## Architecture
```
backend/
  main.py        app factory: /api/health, /api/modules, mounts /api/prefs + /api/<module>, serves frontend/dist
  cli.py         python -m backend.cli {seed,backup,backups,migrate,info,tutor-import}
  mcp_server.py  MCP tools for the Claude tutor — a thin httpx client of the running API (docs/TUTOR_INTEGRATION.md)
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
seed/            tracks.yaml habits.yaml prefs.yaml tutor.yaml stats.yaml
docs/            TUTOR_INTEGRATION.md (report for the tutor, MCP config, tool list), import_session.example.json
scripts/         dev.sh · focusos.command · check_module_boundaries.py
data/            (gitignored) focusos.db, backups/, server.log
```

### Module map (✓ = implemented)
| module | owns | status | publishes | consumes |
|---|---|---|---|---|
| habits | habits, checks, streaks, never-miss-twice, heatmap | ✓ M1 | HabitChecked/Unchecked | — |
| sessions | focus timer, pause, distraction log, ratings, today summary, hour×dow heatmap | ✓ M1 | SessionStarted/Completed, DistractionLogged | — |
| practice | question log, quick defaults, tag autocomplete, topic stats, trend; SRS in M2 | ✓ M1, SRS ✓ M2 | QuestionLogged, ReviewItemReviewed | — |
| tracks | tracks (seeded), curriculum items + progress log (TradingInterview); projects in M2 | ✓ M1, projects ✓ M2 | CurriculumItemUpdated, ProjectLogged | — |
| braingym | cube timer + algorithms, chess log | ✓ M2 | CubeSolveLogged, ChessEntryLogged | — |
| applications | job pipeline | ✓ M2 | ApplicationUpdated | — |
| planner | day plan, blocks, start/skip/smallest-action, MVD, stats; draft generator in M2; **day plans** (2026-11): header (summary/window/hard stop/deferred/revision), block notes/learning_track/mode/optional/priority, tutor topic (by opaque topic id) + due-item links, idempotent `PUT /day`, `GET /day` view with coverage, update/move/carry-over, tutor-session handlers | ✓ M1, generate ✓ M2, day plans ✓ 2026-11 | PlanCreated, BlockStarted/Completed/Skipped | SessionCompleted, TutorSessionStarted/Ended, tutor (`due_items`, `mastery`, `sessions_for_blocks`, `attempts_by_ids`, `resolve_topic_slug`, `topics_by_ids`, `get_track`) |
| review | morning plan, shutdown (+backup); weekly review in M3 | ✓ M1 (weekly M3) | MorningPlanDone, DayShutdown, WeeklyReviewCompleted (M3) | — |
| profile | **stats radar**: configurable attributes + weighted sources (`tutor_track`, `track_practice`, `track_progress`, `self_rating`), 0–100 scoring with confidence/basis, immutable snapshots (+ per-track progress rows and an overall figure since 2026-11-25) + attribute/track history; best hours; focus analytics + operating manual in M3 | stats ✓ 2026-11, rest M3 | — | DayShutdown, TutorSessionEnded (M3: Session/Question/Habit/Block) |
| agents | providers none/ollama (anthropic M4), CoachAgent, proposals, run log, worker thread | ✓ M1 (4 agents M4) | ProposalDecided | BlockSkipped, DayShutdown |
| tutor | **learning tracks** (editable, weighted, archivable groups of topics; per-track + overall progress), Claude-tutor sessions (optionally linked to a planner block via `plan_block_id`), attempts (hint rung, error tags), topics (move/archive/restore), mastery, habit notes, review rule; mirrors attempts on practice-kind tracks into practice; `delete_session` for empty sessions | ✓ M2.5, tracks ✓ 2026-11-25 | TutorSessionStarted, TutorSessionEnded (practice publishes QuestionLogged for mirrors) | practice (`log_question`), tracks (`get_track` validates `plan_track_key`) |

Frontend features (`src/features/`): today (composition), focus, habits, practice, tracks, planner, review,
settings, agents — M1; applications, braingym — M2 (practice review dialog and tracks projects section too);
profile (Stats radar, Settings → Stats attributes editor) — 2026-11; planner's `DayPlanCard` (the Today view's
plan by date: timeline, coverage, deferred notes, carry-over) — 2026-11. Each exports its page plus the pieces Today embeds via `index.ts`.

### Keyboard map (M1 + M2)
Global: `s` start next block · `k` skip next block · `d` log distraction · `q` quick-log question ·
`h 1..9` toggle habit · `g t/f/h/q/k/p/r/a/b/m/g/,` navigate · `?` shortcuts · `esc` close.
**Global and page keys are suppressed while any Dialog or the `?` overlay is open** (modal hotkey scope).
Focus page: `space` pause/resume · `f` finish (digits rate, `s/p/a` outcome) · `e` edit intention.
Planner page: `n` add block · `mod+s` save · `mod+g` generate draft · `r` review (when the next block is a
review block) · `←/→` day · `t` today · `c` copy plan from previous day; skip dialog `t/a/u/i/o` reasons.
Review: digits rate · `mod+enter` submit · `mod+g` draft the day from the saved top 3.
Practice form: `alt+s/f/h` outcome, Enter submits.
Practice review mode (M2): `r` open · `space` reveal · `1–4` rate · `x x` (twice within 2 s) dequeue.
Tracks: `o` open TradingInterview · `l` log progress · `n` add module · `j/k` select module ·
`p` new project · `↑/↓` select project · `w` log work (first active project when none selected) · `e` edit project.
Applications (M2): `n` new · `↑/↓` select · `e`/Enter edit (Enter only when no control has focus) ·
`]`/`[` stage · `x` delete (`y` confirms).
Brain gym (M2): `space` hold-to-time · `2` +2 · `x` DNF · `n` scramble · `backspace` delete last · `a` algorithm ·
`c` chess log. Agents: `a/r` accept/reject.
Profile (stats radar): `n` save a snapshot (Enter saves) · Enter/Space on a table row shows that attribute's history.
**Touch** (iPad/iPhone): every hotkey-only action also has a button; the shell's floating **+** (touch screens
only) fires the global `q/s/k/d` through `registry.trigger(combo, group)`, which honours modal depth like a key press.
Today (day plan card): `←/→` previous/next day · `t` back to today · `/today?day=YYYY-MM-DD` opens a day (old `/?day=` links redirect); block actions are buttons (Start/Done/Partial/Skip/Move/Undo).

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
- 2026-12-14 **The app opens on the Profile.** `/` is the profile (stats radar first, learning-progress bars
  below it); Today moved to `/today` (`g t`), `/profile` and the old `/?day=YYYY-MM-DD` deep link redirect
  (`app/Home.tsx`). Profile is first in the sidebar and the phone tab bar (Profile · Today · Focus · Habits ·
  More). On phones the profile shows only the stats card: no progress bars, no page title (the top bar has it).
- 2026-12-13 **Phone layout (below 768px, `useIsPhone`)** for the three phone jobs (habits, focus blocks, day plan):
  bottom tab bar Today · Focus · Habits · More (More = bottom sheet with "Log a question" + all pages; no floating +),
  `Dialog` becomes a bottom sheet sized to `visualViewport` so the iOS keyboard never covers it, Today = `NowCard`
  (running session, or next block with Start / Done (second tap confirms: it credits work without a session) / Skip)
  + habits + plan, the desktop overview folded under "More today"; Focus = big clock with Pause/Distraction/Finish
  above the tab bar and a screen wake lock (phone, running only, never while paused); Habits = large toggles, details
  fold open (heatmap fetched on open, scrolled to the newest week). Phone branches render one tree (JS, not CSS) so
  hotkeys never double-register. A Mac window narrower than 768px also gets the phone layout (accepted).
  Tailscale + Cisco Secure Client's socket filter on the same Mac dropped long Claude API connections (ECONNRESET);
  Cisco was uninstalled, but the drops came back: the real cause was Tailscale's DNS (`accept-dns`), which made every
  IPv6 TLS connection to api.anthropic.com fail (curl exit 35) while IPv4 worked. The Mac now runs
  `tailscale set --accept-dns=false` (the phone keeps MagicDNS); see docs/REMOTE_ACCESS.md.
- 2026-12-13 **iPad/iPhone = browsers on the Mac's server, over Tailscale.** No sync, no second database, no login:
  the server stays on `127.0.0.1` and `tailscale serve` (HTTPS, tailnet only) forwards to it, so the trust boundary is
  "devices on Tony's tailnet". `scripts/setup-tailscale.sh` refuses while Tailscale Funnel is on for the Mac and
  won't replace another HTTPS serve mapping. UI rules: desktop classes stay as they were, phone layouts are
  mobile-first below `sm`/`md` (sidebar → top bar + drawer below md); touch-only additions use `pointer-coarse:`
  (hide `<kbd>` hints, 44px targets, ≥16px fields so iOS doesn't zoom, Dialog × button) or `any-pointer-coarse:`
  (floating quick actions, brain-gym touch pad, applications action bar). iPadOS reports a coarse pointer even with
  a Magic Keyboard, so hints are hidden there while the keys still work. The drawer is tied to the history entry
  it opened on and closes at md width, so it can never leave page hotkeys suppressed. Home-screen install via
  `public/manifest.webmanifest` + apple meta tags (black-translucent status bar, safe-area insets); no service
  worker, so the app needs the Mac awake. Verified with Playwright touch emulation at 390×844, 820×1180, 1180×820
  and 1280×800 (no page-level horizontal overflow); real devices not yet tried.
- 2026-11-17 **Day plans extend the planner; no `day_plans` table.** A chat spec asked for `day_plans`/`plan_blocks`
  keyed by date with topic/item/session link tables. The planner already had exactly that shape (`plans.day_key`
  unique, `plan_blocks`), so the feature extends it instead of adding a second plan per day: new plan columns
  (`summary`, `work_window_start`, `hard_stop`, `deferred_notes`, `revision`), new block columns (`notes`, `area` (now `learning_track`),
  `mode`, `optional`, `priority`, `status_note`, `moved_to_block_id`, `actual_start/end`, `external_id`),
  `plan_block_topics` / `plan_block_items` (slugs and attempt ids as strings/ints — no cross-module FKs), and
  `tutor_sessions.plan_block_id` (opaque, like `focus_sessions.plan_block_id`) instead of a `plan_block_sessions`
  table. Vocabulary mapping: "study" = `focus`, "in_progress" = `active`, `title` = `action`, `app` source =
  `manual`; new enum values `BlockKind` meal/unavailable/project/stop, `BlockStatus.moved`, `PlanSource`
  chat/carryover. **`plan_blocks.track_key` is nullable**: break/meal/unavailable/stop have no track and are never
  the "next block"; work kinds derive a track kind first (project → `projects`, admin → none) and otherwise from
  `area` (Prob/Stats → probability, Fin → brainteasers, Code → leetcode, Code + `ml-` topic → ml_pipelines; see the
  2026-11-17 "Day plans fixes" entry). Tutor ↔ planner linking goes through events
  (`TutorSessionStarted`/`TutorSessionEnded` carry `plan_block_id`, `block_status`, `ended_at`) because planner
  already depends on tutor's service. `PUT /planner/day` replaces only `planned` blocks, keeps the rest, rejects
  overlap with active/done/partial blocks (skipped/moved don't hold their slot), and refuses a stale
  `expected_revision` with the current plan in the 409 detail. `move_block`: planned → `moved`; a `partial` block
  keeps its status (half credit) and gets `moved_to_block_id`. Unscheduled (timeless) blocks from the spec's §4.6
  were not built; move/carry-over search the window for a free slot and report what did not fit. MCP tools:
  `set_day_plan`, `get_day_plan`, `update_block`, `move_block`, `carry_over`, `delete_session` (empty sessions
  only); `start_session(block_id)` / `end_session(block_status)`; 23 tools in total.
  A one-off script (removed once run) imported session #13's plan as 2026-11-17 and deleted sessions #12/#13.
- 2026-11-17 **Day plans review fixes.** Dropping a carried-over copy (re-plan via `set_day`, editor save, delete
  plan) restores its source (`moved` → `planned`; a `partial` source loses its link) so carried work never
  vanishes. Coverage counts covered (superseded) items back into the totals. The Today card offers a one-tap
  carry-over on past days (to today) and a "yesterday has N unfinished" prompt on today. `completion_stats`
  keeps `moved` blocks as not done and reports `moved`. A partial block's copy is sized to its remainder (< 5 min
  left → not carried). `update_block`: `active` → `planned` allowed without a focus session; undo refused once
  the remainder was carried over; `actual_start` is never invented on a manual "done". The editor sends
  `expected_revision` and gets a 409 toast when the plan changed elsewhere (`toastError` shows structured 409
  messages). Deleting an open tutor session linked to a block is refused. `set_day_plan`'s docstring now says
  work blocks need `area` or `track_key`, that it replaces UI-edited and carried-over planned blocks, and that
  `""` clears summary/deferred notes.
- 2026-11-17 **Day plans fixes: fresh block responses, topic areas, kind-first tracks.** (1) `PATCH`/`GET
  /planner/blocks/{id}` return `DayBlockOut` re-read through `day_view` after the commit, so `update_block`'s
  response (MCP too) can never disagree with `get_day_plan` (it used to return the in-memory row without
  `topics`/`items`). (2) Topic slugs are looked up across all areas: a slug that exists nowhere is "unknown topic
  slug(s)"; one from another area is "topic(s) X (area Prob) don't match block area Code". **Rule chosen: `review`
  blocks may mix areas** (evening recall spans Prob/Fin/Code; their track follows `area`, else the first topic's
  area); every other kind must match. (3) The track rule is kind first: `project` → new seed track `projects`
  (tier 2, target 0 so the draft planner ignores it; name wifi_scanner/dsp_projects/fpga explicitly instead),
  `admin` → no track (trackless admin blocks can be done/skipped/moved, not started), study/review/habit by area
  as before. The old rule filed project time under leetcode and buffers under applications. Migration
  `3c7d1e5a9b42` re-filed chat-written blocks only (draft/manual plans chose tracks explicitly). The editor only
  demands a track for focus/review/habit rows.
- 2026-11-25 **Learning tracks replace the tutor's area enum.** `TutorArea` (Prob/Stats/Fin/Code) was baked
  into topics, attempts, the MCP tool schemas, the planner (`area`, area → track rule, `plan_block_topics`),
  the stats radar (`tutor_area` sources with name prefixes) and the frontend. It is now an editable entity:
  `tutor_tracks` (slug, status active|archived, weight, target_level, `plan_track_key` = the priority track
  day plans and the practice mirror file the work under). Rules: topics belong to one track; archiving never
  deletes (mastery, attempts, snapshots stay) and `include_archived` flags bring archived rows back into
  `mastery` / `due_items` / `error_tag_counts` / `progress` / `get_stats`; `log_attempt` on an archived topic
  is a 409 naming `restore_topic` / `restore_track`. Progress (`tutor/progress.py`): topic = min(1,
  level/target), track = mean over active topics (no topics → None, excluded), overall = weight-weighted mean
  of active tracks. Planner: blocks carry `learning_track` (slug; first topic's track when omitted), links
  store the opaque `topic_id`, `track_key` derives from the learning track's `plan_track_key` (kind-first rule
  unchanged), `review` blocks may mix tracks, archived topics cannot be planned. Stats: `tutor_track` sources
  (migrated mechanically: one per track that now holds the topics the old area source matched; edit in
  Settings), snapshots store `overall_progress` + `stat_snapshot_tracks` (active tracks only; old snapshots
  keep their values). MCP: 31 tools (`list_tracks`, `add_track`, `update_track`, `archive_track`,
  `restore_track`, `move_topic`, `archive_topic`, `restore_topic`; `track` arguments take a slug or name;
  `get_stats_history(track=)`). Migration `7d2e4f1a9c03` builds the tracks from the old areas + name
  prefixes (`tutor/legacy.py`, unit-tested on the live names), strips the prefixes, re-slugs, archives
  Probability (quant) and Quant finance, and refuses to guess (fallback "<Area> (legacy)" track, or a hard
  error on a slug clash). Practice mirror now follows `plan_track_key` (only probability / brainteasers /
  leetcode tracks mirror), so ML/CUDA/agent attempts no longer inflate LeetCode counts. Seeds:
  `seed/tutor.yaml` lists tracks with topics; `seed/stats.yaml` uses `tutor_track` refs. Review follow-ups:
  the migration validates everything (slug clashes, orphan plan links) before its first DDL and drops leftover
  tables first, so a data problem leaves the database at the previous revision and re-runnable
  (`backend/tests/test_tutor_tracks_migration.py` covers a populated legacy DB and both failure paths);
  `run_migrations` writes a backup whenever a migration is pending; an old `tutor_area` source's weight is
  split evenly across the tracks it expands to; track names may not resolve to another track by name or
  slug; topic routes use `{ref:path}` and the MCP tools URL-encode refs ("Conditional/Bayes"); `restore_topic`
  inside an archived track is refused naming `restore_track`; the seed skips a topic slug that exists in any
  track (a moved topic is not re-created; a renamed one would be, so edit the yaml too). Same evening: the
  tutor chat (still on the pre-upgrade MCP process, which Claude Desktop keeps alive) could not attach due
  items (the old formatter read `area`) and wrote tomorrow's plan without links or learning tracks. Lesson:
  **an MCP-facing API change needs a Claude Desktop restart**, and the API should keep accepting the chat's
  old vocabulary where cheap: legacy prefixed slugs (`ml-training-loop`) resolve through `legacy.py`, and
  a learning-track slug given as `track_key` becomes `learning_track`.
- 2026-11-22 **Neutral framing for publication.** The repo is published without the author's data or
  job-search framing: `BRIEF.md` §1 describes interest in several fields and a system that beats
  procrastination with active feedback; Tier 1 is "core practice" (`Tier` comment, Tracks/Settings labels,
  seed comment); the coach prompt is bumped to `coach.v2.md` with a neutral persona (v1 kept, never edited);
  test fixtures use made-up organisations; the one-off 2026-11-17 import script is removed. Functionality
  is unchanged. `data/` and `.env` were never committed.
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
- 2026-10-26 **M1 shipped three migrations** (wave-1 tables, planner+agents) rather than one, so live dev servers
  worked for the frontend builders mid-milestone. Still: migrations are generated by the integrating agent only.
- 2026-10-26 **Agents run event-triggered jobs on a daemon worker thread** (inline in tests); `POST /api/agents/run`
  is synchronous. `edited_payload` on decide replaces the whole payload. LLM timeout default 120 s (llama3.2 cold start ≈ 57 s).
- 2026-10-26 **Sessions stays a leaf**: `TodaySummary` has no tier field; consumers map `by_track` → tier via tracks.
- 2026-10-26 **Frontend feature boundary**: features import each other only via `index.ts`; shared hooks that several
  features need (`useTracks`, `usePrefs`) were created before the parallel build so nobody waited on anyone.
- 2026-10-26 **Review fixes that changed rules**: an *abandoned* session puts its block back to `planned` with
  no credit (partial = half, disclosed); skipped blocks can never be deleted by the editor (evidence);
  a block may cross midnight if it ends before the 04:00 rollover and pre-rollover times sort last;
  `get_plan`/`next_block`/`skip_block` self-heal an `active` block whose session already finished;
  proposal decisions are an atomic `UPDATE … WHERE status='proposed'`; weekly never-miss-twice warns
  as soon as every remaining day must be checked (`>=`); `focus_rating` is optional only for abandoned
  sessions; a distraction may be logged with an empty note ("distraction"); the quick-log stopwatch
  never auto-fills minutes (explicit "use"); the Tracks table's "this week" is focus-session time via
  `GET /api/sessions/by-track`, module-log minutes stay on the TradingInterview panel.
- 2026-10-26 **Commits while builders are active skip pre-commit** (`--no-verify`): the hook's stash/restore races
  with files other agents are writing. `make check` is the gate instead.
- 2026-10-27 **KaTeX for maths in free text** (`$x$`, `$$…$$`, `` `code` ``): bundled from npm, never a CDN, so the
  app stays offline. Parsing is pure (`frontend/src/lib/richtext.ts`, Pandoc-style rules so "$5 and $10" is not
  maths); `MathText` is the only renderer. Used for practice insights first; reuse it for lessons/notes.
- 2026-10-27 **Test fixtures that fake time must also patch the router's `today_key`**: the sessions tests broke the
  day after they were written because only the service clock was faked (planner already did both).
- 2026-10-29 **M2 decisions.** SRS is standard SM-2: ease unchanged on `again` (interval → 1, lapse += 1), the usual
  formula on hard/good/easy, floor 1.3, stored to 2 dp; `Question.review_item_id` stays a plain int column to avoid a
  circular FK between `questions` and `review_items`. Project log minutes count toward the track's weekly minutes
  (`GET /api/tracks/progress`); log entries can be deleted (`DELETE /projects/{id}/log/{entry_id}`), minutes ≤ 1440.
  An application counts as "sent" when stage ≥ applied; `applied_day` is stamped once (or backfilled via
  `ApplicationCreate.applied_day`) and never rewritten. Cube averages follow WCA rules: below 100 solves drop one best
  and one worst with at most one DNF; at 100+ trim 5 % per side with that many DNFs allowed; fewer solves than the
  window → null. Penalties are edited with `PATCH /solves/{id}`.
- 2026-10-29 **Draft generator** (`POST /api/planner/generate` → `GenerateResult {plan, unplaced_top3, dropped_minutes}`):
  fixed blocks (reviews, MVD questions, applications admin, protected Tier 3) are charged against the budget in that
  order and dropped when they do not fit (`dropped_minutes` says how much); then deficit-weighted allocation
  (tier weight × track weight × deficit ratio, per-day cap = deficit / days left); order review → Tier 1 →
  admin → Tier 2 → Tier 3; breaks as gaps, 45-min lunch gap after 13:00. "Done this week" = focus sessions +
  curriculum/project logs + brain-gym logs (a session that is also logged as project work counts twice: log one or
  the other). Only *unsent* applications with a deadline within 7 days of the plan day trigger the admin block.
  top3 entries are matched to a track by key/name substring and used verbatim as the action; unmatched entries are
  never pinned to a track — they come back in `unplaced_top3` (the M4 PlannerAgent is the judgement layer).
  Today's draft starts at max(window start, now rounded up to 5 min). 201 new / 409 if a plan exists (message says
  "manual plan" or "rule-generated draft") / `replace: true` → 200, never when a block has left `planned`.
  `applications_per_day` pref (seed 1, Settings > Minimum viable day) is the daily quota. Migration `6a64642dae9e`.
- 2026-10-29 **Hotkeys are scoped**: `Dialog` (and the `?` overlay) push a modal depth on the registry and provide a
  `modal` hotkey scope to their children; while any modal is open, global/page bindings are ignored, so `s`/`k`/`d`/`q`
  cannot fire under a review or edit dialog. Review-dialog `x` needs a second press within 2 s.
- 2026-11-05 **Tutor integration (M2.5).** New `tutor` module + `backend/mcp_server.py` (Python MCP SDK 2.x,
  `MCPServer`, stdio) so a Claude Desktop tutor chat can log attempts and read due items/mastery. The MCP server
  calls the running API (single writer, clear error when the app is down) rather than opening SQLite. Attempts are
  mirrored into `practice` as questions with `source="Claude tutor"` and `auto_enqueue=False` (the tutor's own
  review rule schedules them; the app's SM-2 queue is not fed). Interview deadlines go to `applications`, not a new
  table. Review rule: wrong/rung 4 → 0 d; right_idea_flawed/rung 2–3 → +2; correct rung 0 within target with a
  variant → +14 (+30 on repeat); correct rung 0 → +5; else +3 (our gap-filler). One open tutor session at a time.
  Migration `24ae8d3f0d79`. Claude Desktop config written to `~/Library/Application Support/Claude/` (app installed and
  connected on 2026-11-05).
- 2026-11-05 **MCP tools take `tutor_session_id`, optional.** Claude Desktop's `log_attempt` calls arrived without a
  `session_id` argument (server log: `rejected arguments: ['session_id']`), so the tools name it `tutor_session_id`
  and default to the one open session (API: `AttemptCreate.session_id` optional, `GET /tutor/sessions/current`,
  `POST /tutor/sessions/current/end`; "no tutor session is open" → 409 for writes, 404 for the GET).
  `backend/tests/test_mcp_server.py` drives the tools through the SDK call path with `_http` swapped for a TestClient.
  Claude Desktop keeps the MCP server process alive, so restart it after changing `backend/mcp_server.py`.
- 2026-11-15 **Stats radar (profile, first slice of M3).** Attributes are rows, not code: `stat_attributes` +
  `stat_attribute_sources` (kinds `tutor_area` with topic prefix/exclude filters, `track_practice`, `track_progress`,
  `self_rating`; weight; `fallback` = used only when nothing else has data). Scoring is pure (`profile/scoring.py`):
  tutor mastery = mean level/4 over *seen* topics, practice = solved/attempts over 90 days (hint ≠ solved),
  progress = mean `progress_pct`; attribute = weighted mean of sources with data, confidence = weighted mean of
  min(1, n/40 attempts) / min(1, n/5 items) / 0.3 for self-ratings; **no data is `null`, never 0**. Snapshots
  (`stat_snapshots` + `stat_snapshot_values` carrying the attribute *name*) are immutable history — no edit/delete
  endpoints, `rebuild()` must never touch them. Triggers: manual (unlimited), `weekly` at the first `DayShutdown`
  of an ISO week, `tutor_session` on the new `TutorSessionEnded` event with ≥ 1 attempt (pref
  `stats_snapshot_on_tutor_session`, seeded true); at most one automatic snapshot per day. 3–10 active attributes.
  `seed/stats.yaml` is applied only when the table is empty so Settings edits survive re-seeding. New seeded tracks
  `wifi_scanner` (tier 2, target 0) and `ml_pipelines` (Tony's live row). `MasteryOut.attempts` added for the tutor.
  MCP tools `get_stats` / `save_stats_snapshot` / `get_stats_history`. Chart colours were validated with the
  dataviz palette checker per theme: dark current `#5b8def` / compared `#c4860a`, light `#2f5fd0` / `#b45309`
  (the accent token itself fails the dark lightness band). Migration `b603b06f5df7`.
- 2026-11-15 **Stats radar review fixes.** `TutorSessionEnded.day_key` is the session's *end* day (a session
  straddling the 04:00 rollover belongs to the day it ended). A practice window of N days means the last N day keys
  including today (today−(N−1) … today), counted with the new uncapped `PracticeService.outcome_counts` rather
  than `list_questions` (which caps at 1000). `HistoryPoint.attribute_name` stores the name at snapshot time so
  renames and re-used keys stay readable. The one-automatic-snapshot-per-day rule means a tutor-session snapshot
  on the week's first shutdown day stands in for that week's weekly snapshot (documented, not changed).
  Per-source scores/confidences are rounded for display only; `combine` uses the exact values.
  `seed/tutor.yaml` now carries the 12 "ML:" Code topics so a fresh DB matches the `ml_engineering` attribute.
