# Prompts

One file per agent and version: `coach.v1.md`, `planner.v1.md`, … Each file has a `## System` and a
`## User` section; the user section is a template rendered with the run context. Bump the version
(never edit in place) once a prompt has been used for real runs, so the run log stays interpretable.
