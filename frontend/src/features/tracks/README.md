# features/tracks

Owned by the frontend-feature-builder for the `tracks` feature. Mirror the backend module's `schemas.py` in
`types.ts`; put the page component in `TracksPage.tsx` and export it for `src/app/routes.tsx`.

## M2: projects

Exports (`index.ts`): `ProjectsSection` (Tracks page, after curricula), `NextActionsList` (active projects'
next actions, max 5, for Today), `useProjects`, `useProjectLog`, `useCreateProject`, `useUpdateProject`,
`useDeleteProject`, `useLogProjectEntry`, pure helpers `sortProjects`, `relativeDay`, `parseMinutesInput`,
`nextActions`, and the `Project*` types. Project mutations invalidate all `['tracks', …]` queries and `['today']`.

Hotkeys (group "Tracks"; off while a dialog is open): `p` new project · `w` log work on the selected project ·
`e` edit the selected project · `↑/↓` move the project selection (`w` with nothing selected logs on the first
active project). Projects are also selected by click (separate from the TradingInterview panel's
`j/k`, which is bound to its module list). The log-work dialog lists recent entries with a `×` (confirm, then
`DELETE …/log/{entry_id}`); minutes max 1440. Editing a project sends `""` to clear next action / blockers. Existing: `o` open site · `l` log progress · `n` add module · `j/k`.
Dialogs: Enter submits from single-line fields, `mod+enter` from text areas; the log-work dialog stays open
after each entry (Esc closes).
