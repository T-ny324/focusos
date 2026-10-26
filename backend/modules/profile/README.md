# profile

"Know thyself": focus quality by hour × weekday, planned vs actual, estimation accuracy, procrastination
triggers, avoided tracks, skill radar, practice accuracy trends, and the plain-English "operating manual
for Tony" (rule-based; LLM-enhanced via ProfilerAgent in M4).

## Events
- Consumes: `SessionCompleted`, `QuestionLogged`, `HabitChecked`, `HabitUnchecked`, `BlockCompleted`,
  `BlockSkipped`, `PlanCreated`, `DayShutdown`.
- Publishes: none.

## Rules
- Materialised stats are a cache: `rebuild()` must reproduce them from source modules exactly.
- `best_hours()` is consumed by the planner; it returns a wake-time default with `confidence=0` until there
  are enough rated sessions (≥ 20).
