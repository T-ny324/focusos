# Build Brief: "FocusOS" — a local-first personal operating system for habits, deep work and self-knowledge

> Paste this whole file into Claude Code (or save it in an empty repo as `BRIEF.md` and say: "Read BRIEF.md and follow it exactly.").

---

## 0. How I want you to work (read first)

1. **Start in plan mode.** Do not write application code until I have approved the plan.
2. **Ask me up to 8 clarifying questions first**, in a single batch, only where the answer genuinely changes the design (e.g. my usual wake/sleep times, how many hours per day I can realistically commit, whether I want the in-app LLM agents on from day one). For anything else, choose a sensible default and list it under "Assumptions" in the plan.
3. **Build in milestones (Section 9). Stop at the end of each milestone**, show me how to run it, summarise what works, and wait for my go-ahead.
4. **Work modularly with subagents.** After the shared core and interface contracts exist (Milestone 0), delegate each feature module to its own subagent, run independent modules in parallel where they don't touch the same files, then use a separate integration subagent and a separate reviewer subagent that has not seen the implementation process. Details in Section 8.
5. **Keep a living `CLAUDE.md`** at the repo root: architecture summary, module map, commands, conventions, and a "decisions log". Update it at every milestone so any future session (or subagent) can pick up cold.
6. **Prefer boring, reliable technology over cleverness.** This is a tool I must open every single day; startup friction is the enemy.

---

## 1. Who I am and why this exists

- I'm Tony (Mac, VS Code, comfortable with Python, MATLAB, LaTeX, some web dev; relearning C++).
- I'm interested in a range of fields: quantitative problem solving, algorithms, FPGA and DSP, quantum engineering, agentic AI, and the cube and chess for fun. I want to make steady progress across all of them instead of drifting between them.
- My problem: I struggle to use each day well. I know *what* I should be doing but I procrastinate, I'm inconsistent, and I lack a system. I want a tool that gives me **active feedback** and:
  1. **Plans** my day around clear priorities,
  2. **Tracks** what I actually do (habits, focus sessions, practice questions, project progress),
  3. **Fights procrastination** actively (low-friction starts, accountability, honest feedback),
  4. **Teaches me time management** over time through data about myself,
  5. **Builds a profile of me**: when I focus best, what I avoid, what I'm improving at, how my skills are growing.
- It runs **locally, for me only**. No accounts, no cloud, no telemetry.

---

## 2. My priorities (encode these as seed data AND as planning weights)

### Tier 1 — Core practice (non-negotiable, highest weight)
- **TradingInterview.com courses** (paid, so it gets priority). Track course modules/lessons manually: module name, % complete, time spent, notes. **Do not scrape or automate the site** — manual logging plus a quick "open TradingInterview" link only.
- **Probability questions** — log each question attempted: source, topic tag (conditional prob, expectation, Markov chains, combinatorics, martingales, etc.), difficulty, solved/failed/needed-hint, time taken, key insight.
- **Brainteasers / mental maths** — same logging structure as above.
- **LeetCode / DSA** — problem name/number, pattern tag (two pointers, DP, graphs…), language (C++ or Python), outcome, time, insight. I'm relearning C++.
- **Applications pipeline** (lightweight): organisation, role, stage, next action, deadline. Not a full CRM; just enough to make "send 2 applications" a trackable daily item.

### Tier 2 — Deep skills (medium weight)
- **FPGA self-study** (HDL, timing, DSP on FPGA).
- **Quantum engineering** — self-teaching the 4th-year module.
- **DSP projects** (personal engineering projects).
- **Agentic AI** — learning to build agents that automate workflows. (Note: this app's own agent layer, Section 6, is deliberately a learning vehicle for this.)

### Tier 3 — Brain gym (low weight, but protected)
- Rubik's cube (algorithms learned, solve times — a timer with averages like ao5/ao12 would be lovely).
- Chess (learning: games played, puzzles solved, rating if I add one, openings studied).
- Other puzzles.

### Baseline habits (configurable)
Sleep/wake time, exercise, no-phone first hour, daily shutdown ritual. Make the habit list fully editable; seed a few sensible defaults I can delete.

---

## 3. Core product features

### 3.1 "Today" screen (the home page — must load instantly)
- Today's **plan as time blocks** (from the Planner), each linked to a track.
- A single, prominent **"Start next block"** button. One click starts a focus timer for the next block. Starting must take under 5 seconds.
- Habit check-offs for today.
- Small status strip: focus minutes today vs target, Tier 1 progress today, current streaks.

### 3.2 Focus sessions
- Configurable timer (Pomodoro 25/5, or deep-work 50/10, or free-run).
- Each session records: track, intention ("what exactly will I finish?"), start/end, interruptions count, self-rated focus (1–5), and outcome (done / partial / abandoned).
- **Distraction log**: one keystroke to note "I got distracted by X" without stopping the timer.
- Keyboard-first: global shortcuts for start/pause/log-distraction.

### 3.3 Habits
- Daily/weekly habits, streaks, and a **"never miss twice"** rule: missing one day is fine; the app flags a second consecutive miss.
- GitHub-style heatmap per habit.

### 3.4 Practice logs + spaced repetition
- Unified question log for probability, brainteasers, LeetCode (Section 2 fields).
- **Mistake-driven spaced repetition**: anything failed or needing a hint enters a review queue (simple SM-2 or Leitner boxes). The Planner pulls due reviews into the day.
- Per-topic accuracy and speed trends, so I can see weak topics.

### 3.5 Skill tracks & curricula
- Each Tier 2/3 track is a mini-curriculum: ordered milestones/resources I define (e.g. FPGA: "blinky on dev board" → "UART" → "FIR filter in Verilog"…). Progress bars per track.
- Project log for engineering projects: goal, next action, blockers, log entries.

### 3.6 Anti-procrastination toolkit (this is the point of the app — design it carefully)
- **Implementation intentions**: each planned block is phrased "At [time] I will [specific action] at [place]".
- **Smallest next action**: if I'm stuck or skipping a block, the app asks "What's the 2-minute version of this?" and offers to start a 5-minute timer instead.
- **Minimum viable day**: a defined fallback plan for bad days (e.g. 3 probability questions + 1 LeetCode + habits). Hitting it keeps the streak alive.
- **Honest skip logging**: skipping a block requires one tap to choose a reason (tired / avoided it / unclear task / interrupted / other). This feeds the profile.
- **Morning plan (< 2 min)** and **evening shutdown (< 3 min)** rituals: plan tomorrow's top 3, rate the day, note one lesson.

### 3.7 Weekly review
- Auto-generated summary: hours per track vs targets, Tier 1 consistency, completion rate of planned blocks, top skip reasons, weakest practice topics, streaks.
- Prompts me to set next week's targets and adjust track weights.

### 3.8 Self-profile ("Know thyself" page)
Built purely from my own data:
- Focus quality by **hour of day** and **day of week** (heatmap) → when I should schedule hard work.
- Planned vs actual time per track; estimation accuracy (how badly I underestimate tasks).
- Most common procrastination triggers and which tracks I avoid.
- Skill radar across tracks; practice accuracy trends.
- A short, plain-English "operating manual for Tony" summary that updates weekly (rule-based by default, LLM-enhanced if enabled).

### 3.9 Data ownership
- Export everything to JSON/CSV. Automatic daily backup of the SQLite file to a local folder (keep last N).

---

## 4. Explicit non-goals
- No multi-user, auth, cloud sync, mobile app, notifications to phone, or social features.
- No heavy gamification (XP, levels, badges). Streaks and honest stats only.
- No scraping of TradingInterview, LeetCode, or chess sites. Manual logging plus outbound links.
- Don't build a full calendar app; time blocks within a day are enough.

---

## 5. Tech stack & architecture (defaults — challenge them in the plan only if you have a strong reason)

- **Backend:** Python 3.12, FastAPI, SQLModel (or SQLAlchemy 2.0) on **SQLite**, Alembic migrations, Pydantic schemas. Bind to `127.0.0.1` only.
- **Frontend:** React + TypeScript + Vite + Tailwind; Recharts (or similar) for charts. Keyboard-first UX, dark mode.
- **Run:** a single command (`make dev` or `./run.sh`) starts everything; a `make start` production-ish mode serves the built frontend from FastAPI so it's one process. Optional: a macOS launch script so I can open it like an app.
- **Tests:** pytest for backend (unit + API), Vitest for frontend logic. Each module ships with tests.
- **Tooling:** `uv` for Python deps, ruff + mypy, eslint + prettier, pre-commit.

### Modular architecture (hard requirement)
Organise the backend as **self-contained modules** that talk only through defined interfaces:

```
backend/
  core/            # db session, settings, event bus, shared types, clock/timezone utils
  modules/
    habits/
    sessions/      # focus timer + distraction log
    practice/      # question logs + spaced repetition
    tracks/        # skill tracks, curricula, projects
    applications/  # applications pipeline
    planner/       # daily plan generation (rule-based)
    review/        # daily shutdown + weekly review
    profile/       # analytics + self-model
    agents/        # agent layer (Section 6)
frontend/
  src/features/<same module names>/
```

Each module owns: its models, schemas, service layer, router, tests, and a short `README.md` stating its public interface. **Modules never import another module's internals** — they use the other module's service interface or subscribe to domain events on the in-process **event bus** in `core/` (e.g. `SessionCompleted`, `HabitChecked`, `QuestionLogged`, `BlockSkipped`). The planner, review and profile modules should be consumers of events/queries, not tightly coupled to everything.

Timezone: Europe/London. Days roll over at a configurable hour (e.g. 4am) so late nights count as the same day.

---

## 6. In-app agent layer (modular, optional, and a learning project for me)

Design a small agent framework in `modules/agents/`:

- A common interface, e.g. `Agent.run(context: AgentContext) -> Proposal`, where a Proposal is a structured, reviewable suggestion (never a silent write). **I approve or reject proposals in the UI.**
- An **LLM provider abstraction** with three backends: `none` (default, deterministic rule-based logic), `anthropic` (API key from a local `.env`, never committed), and `ollama` (local models). Every agent must work in `none` mode.
- Agents (each its own file/class, independently testable):
  1. **PlannerAgent** — builds tomorrow's time-blocked plan from: tier weights, weekly targets, due spaced-repetition reviews, my best focus hours (from profile), deadlines, and my stated available hours.
  2. **CoachAgent** — when I skip or stall, suggests the smallest next action; at shutdown, gives one blunt, specific observation about the day.
  3. **ReviewAgent** — drafts the weekly review narrative and proposes target/weight adjustments.
  4. **ProfilerAgent** — updates the "operating manual for Tony" from the analytics.
  5. **CurriculumAgent** — given a track goal (e.g. "learn FPGA DSP basics in 8 weeks"), proposes a milestone list I can edit and accept.
- Log every agent run (inputs summary, output, accepted/rejected) so I can study and improve the agents.
- Keep prompts in versioned files (`agents/prompts/*.md`), not inline strings.

---

## 7. UX principles
- **Friction budget:** morning plan < 2 min, starting a block < 5 s, logging a question < 20 s, shutdown < 3 min. Design every form to meet these (sensible defaults, autocomplete for tags, keyboard shortcuts).
- Honest over motivating: show real numbers, not cheerleading.
- Clean, calm, information-dense; no clutter on the Today screen.

---

## 8. Build process with subagents (follow this)

1. **Main agent (you):** produce the plan, then build **Milestone 0** yourself: repo scaffold, `core/` (db, settings, event bus, shared types), the module template, interface contracts (Pydantic schemas + event definitions + service-interface stubs for every module), CI-style `make check` (lint + type-check + tests), and `CLAUDE.md`.
2. **Create project subagent definitions** in `.claude/agents/`, for example:
   - `backend-module-builder` — implements one backend module against its contract, with tests; may only edit `backend/modules/<name>/` (+ migrations).
   - `frontend-feature-builder` — implements one `frontend/src/features/<name>/` against the API contract.
   - `integration-engineer` — wires modules, resolves contract mismatches, runs the full suite.
   - `reviewer` — read-only; reviews a milestone for bugs, contract violations, cross-module imports, missing tests and friction-budget violations; reports findings, does not fix.
3. For each milestone: dispatch builder subagents **in parallel for independent modules** (use separate git worktrees/branches if that avoids conflicts), then run integration, then the reviewer, then fix the reviewer's findings, then `make check` must pass before you report back to me.
4. Commit at the end of every module and milestone with clear messages.

---

## 9. Milestones & acceptance criteria

**M0 — Skeleton & contracts.** App boots with one command; empty Today page; `make check` green; `CLAUDE.md` written; seed data loader for my tracks/habits.

**M1 — Daily-use MVP (priority: I should be using it by the end of this).** Today screen, focus sessions + distraction log, habits + streaks, practice logging (probability / brainteasers / LeetCode), TradingInterview module tracker, manual plan editor, morning plan + evening shutdown, daily backup.
*Acceptance:* I can run a full day — plan, do 4 focus blocks, log 10 questions, check habits, shut down — without touching the database or a terminal after launch.

**M2 — Learning engine.** Spaced-repetition review queue, skill tracks/curricula/projects, applications pipeline, Rubik's cube timer and chess log, rule-based Planner that generates a draft day.

**M3 — Self-knowledge.** Analytics, profile page (focus heatmaps, estimation accuracy, skip reasons, skill radar), weekly review, JSON/CSV export.

**M4 — Agents.** Provider abstraction, the five agents with proposal/approve flow, run logging, Ollama + Anthropic backends behind config.

---

## 10. Definition of done (every milestone)
- `make check` passes (lint, types, tests).
- No module imports another module's internals.
- Friction budgets in Section 7 met for features delivered.
- `CLAUDE.md` and module READMEs updated.
- You give me: how to run it, what's new, known limitations, and the 3 most valuable next steps.

Begin now with Step 0: ask your clarifying questions, then produce the plan.
