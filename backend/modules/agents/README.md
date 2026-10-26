# agents

A small agent framework and a learning vehicle for agentic AI. Every agent produces a **Proposal** that Tony
accepts or rejects in the UI; nothing is written silently. Every run is logged (inputs summary, prompt
version, raw output, decision) so the agents can be studied and improved.

## Providers (`providers/`)
| name | backend | notes |
|---|---|---|
| `none` | deterministic rules | default; every agent must work here |
| `ollama` | local HTTP `POST /api/chat` | default model `llama3.2`; 60 s timeout; failure → rule path |
| `anthropic` | Messages API | M4; key from `.env`, never committed |

## Agents
| agent | trigger | proposal kind | milestone |
|---|---|---|---|
| CoachAgent | `BlockSkipped`, `DayShutdown`, manual | `next_action`, `observation` | M1 |
| PlannerAgent | manual / shutdown | `plan` | M4 |
| ReviewAgent | weekly review | `weekly_review`, `targets` | M4 |
| ProfilerAgent | weekly | `operating_manual` | M4 |
| CurriculumAgent | manual with a goal | `curriculum` | M4 |

## Prompts
`prompts/<agent>.v<N>.md` — versioned files, never inline strings. The version is logged per run.

## Events
- Consumes: `BlockSkipped`, `DayShutdown`, `WeeklyReviewCompleted`.
- Publishes: `ProposalDecided`.
