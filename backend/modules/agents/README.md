# agents

A small agent framework and a learning vehicle for agentic AI. Every agent produces a **Proposal** that Tony
accepts or rejects in the UI; nothing is written silently. Every run is logged (inputs summary, prompt
version, raw output, decision) so the agents can be studied and improved.

**M1 ships:** providers `none` + `ollama`, the CoachAgent, the run log, proposals and the event hooks.
**M4:** PlannerAgent, ReviewAgent, ProfilerAgent, CurriculumAgent, the `anthropic` provider.

## Layout
```
providers/   base.py (LLMProvider protocol, ProviderError, ProviderUnavailableError)
             none.py · ollama.py · anthropic.py (M4 stub) · __init__.py: get_provider(settings)
prompts.py   loader: load_prompt("coach", "v2") -> Prompt(system, user_template, version)
prompts/     coach.v1.md coach.v2.md  (versioned prompt files, never inline strings)
agents/      base.py (Agent, ProposalDraft, ask_for_text) · coach.py (CoachAgent) · __init__.py (registry)
models.py    AgentRun, Proposal
service.py   AgentsService: provider_info · run · list_runs · list_proposals · decide
worker.py    one lazy daemon thread draining a queue of (agent, context); inline in env=test
events.py    BlockSkipped -> coach next_action · DayShutdown -> coach observation
router.py    /api/agents/*
```

## Providers (`providers/`)
| name | backend | notes |
|---|---|---|
| `none` | deterministic rules | default; `available()` is False; every agent must work here |
| `ollama` | local HTTP: `GET /api/tags` (availability, model name matched ignoring `:latest`), `POST /api/chat` (`stream: false`, `temperature: 0.3`, `format: json` when a JSON schema is requested) | settings `ollama_base_url`, `ollama_model` (`llama3.2`), `llm_timeout_seconds` (60 s); any httpx error / non-200 / bad payload → `ProviderError` → rule path |
| `anthropic` | Messages API | M4; the stub reports unavailable and `complete()` raises `NotImplementedError("anthropic provider: M4")` so the app still boots |

`get_provider(settings, client=...)` is the only factory (`client` lets tests inject an
`httpx.MockTransport`). `ProviderInfo.detail` carries the last error or where the model lives.

## Agents
| agent | trigger | proposal kind | milestone |
|---|---|---|---|
| CoachAgent | `BlockSkipped`, `DayShutdown`, manual | `next_action`, `observation` | M1 |
| PlannerAgent | manual / shutdown | `plan` | M4 |
| ReviewAgent | weekly review | `weekly_review`, `targets` | M4 |
| ProfilerAgent | weekly | `operating_manual` | M4 |
| CurriculumAgent | manual with a goal | `curriculum` | M4 |

`Agent.run(ctx, session, provider) -> ProposalDraft(kind, title, summary, payload, inputs_summary,
output_raw, error)`. Every agent has a deterministic rule-based path; the LLM only *enriches* it through
`ask_for_text`, which asks for `{"text": "..."}`, validates the reply (JSON, non-empty, length cap,
agent-specific checks) and never raises — a failed or unavailable LLM leaves the rule text in place and
the reason in `AgentRun.error`. Unknown/invalid context (e.g. a block that is not in the plan) raises
`AgentInputError` (HTTP 422, no run row); an agent crash is logged as a run with `error` and no proposal.

### CoachAgent
- **next_action** (`ctx.block_id` set): reads the block from `planner.get_plan(day)`, the skip reason from
  `ctx.extra["reason"]` (falls back to the block's own `skip_reason`, then `other`), the track name from
  `tracks.get_track`. Rule text per reason (tired / avoided / unclear / interrupted / other); with an LLM, one
  sentence ≤ 25 words starting with a verb (≤ 200 chars enforced). Payload
  `{"block_id", "text", "minutes": 5, "start_now": false, "source": "rule"|"llm"}`.
- **observation** (`ctx.day_key`, no block): facts from `sessions.today_summary`, `planner.completion_stats`
  + `get_plan` (skipped blocks' tracks), `practice.today`, `habits.checked_count`, `review.day_review`. One
  blunt sentence by priority: (1) ≥ 2 skipped blocks → count, dominant reason, shared track; (2) focus
  < 50 % of target; (3) no questions logged; (4) ≥ 5 distractions; (5) plain numbers. With an LLM: ≤ 40 words,
  no exclamation marks (≤ 300 chars enforced). Payload `{"text", "facts", "source"}`.

## Prompts
`prompts/<agent>.v<N>.md` — versioned files, never inline strings. Each has a `## System` section and a
`## User` section; the user section is a template rendered with `str.format_map` (`{task}`, `{facts}`;
write `{{`/`}}` for literal braces). `load_prompt(agent, version)` (or the highest version on disk) returns
`Prompt`; `prompt_version` is logged per run. Bump the version (never edit in place) once a prompt has been
used for real runs, so the run log stays interpretable.

## Run log and proposals (`models.py`)
- `agent_runs`: agent, provider, model, prompt_version, inputs_summary (JSON text), output_raw (the LLM's
  reply, if any), duration_ms, error, day_key (the context's day, else the day at write time), created_at.
- `agent_proposals`: run_id (one per run), agent, kind, title, summary, payload (JSON), status
  `proposed → accepted | rejected`; an accepted `next_action` is applied through
  `planner.smallest_next_action(block_id, SmallestNextAction(text, minutes, start_now))` →
  `applied` (+ `applied_at`) or `failed` (+ `error`, never a 500). `edited_payload` replaces the payload
  before applying. Deciding twice → 409. Observations have nothing to apply and stay `accepted`.

## Endpoints (prefix `/api/agents`)
| method | path | body / query | returns |
|---|---|---|---|
| GET | `/provider` | — | `ProviderInfo` (name, model, available, detail) |
| POST | `/run` | `RunRequest{agent, context}` | `AgentRunOut` (201; synchronous — the manual "ask the coach" button; M4 agents → 501; bad context → 422) |
| GET | `/runs` | `agent=`, `limit=` (1–500, default 50) | `list[AgentRunOut]`, newest first, each with its proposal |
| GET | `/proposals` | `status=proposed` (default) \| any status \| `all`, `limit=` | `list[ProposalOut]`, newest first |
| POST | `/proposals/{id}/decide` | `DecideRequest{accept, edited_payload?}` | `ProposalOut` (404 unknown, 409 already decided) |

## Events
- Consumes: `BlockSkipped` → coach `next_action` (block_id, day_key, extra: reason/note/track_key);
  `DayShutdown` → coach `observation` (day_key). Handlers only enqueue and never raise; jobs run on the
  worker thread in their own session and are logged like manual runs. In `env == "test"` jobs run inline.
  `WeeklyReviewCompleted` → ReviewAgent is M4.
- Publishes: `ProposalDecided(proposal_id, agent, kind, accepted)` after `decide` commits.

## Adding an agent (M4)
1. `prompts/<name>.v1.md` with `## System` and `## User` (`{task}`, `{facts}` or your own placeholders).
2. `agents/<name>.py`: subclass `Agent`, set `name` and `prompt_version`, implement `run()` — read only through
   other modules' `service`/`schemas`, build the rule-based draft first, then `ask_for_text(...)` to enrich.
3. Register it in `agents/__init__.py:agent_registry()`; add its apply path to `AgentsService._apply` if the
   proposal kind writes somewhere; subscribe its trigger in `events.py` if it is event-driven.
4. Tests next to the others; fake the modules you read from the way `tests/conftest.py` fakes the planner.

## Depends on (service interfaces only)
planner (get_plan, completion_stats, smallest_next_action), sessions (today_summary), practice (today),
habits (checked_count), review (day_review), tracks (get_track).
