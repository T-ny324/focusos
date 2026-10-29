# features/applications

Job application pipeline (M2) against `backend/modules/applications` (`types.ts` mirrors its `schemas.py`).
A lightweight tracker, not a CRM: company, role, stage, next action, deadline.

Exports (`index.ts`): `ApplicationsPage`, `NextActionsCard` (for the Today page; max 5 next actions, due-soon
count, sent today / this week), `usePipelineSummary(dayKey?)`, `useDeadlines(days?)` and the types.
Also in `api.ts`: `useApplications(stage?, activeOnly?)`, `useApplication(id)`, `useCreateApplication`,
`useUpdateApplication`, `useDeleteApplication` (mutations invalidate `applicationKeys.all` and `['today']`).

Page: header stats, "due soon" strip (overdue in red), stage filter (Active default, each stage, All),
table sorted by priority, deadline (nulls last), updated desc. `ApplicationDialog` creates and edits;
Enter submits from single-line fields, `mod+enter` from notes. On edit only changed fields are PATCHed and
cleared optional fields are sent as `""`.

Hotkeys (group "Applications", disabled while a dialog is open): `n` new · `↑/↓` select · `e` edit · `Enter` edit (only when no button/link/input has focus) ·
`]` / `[` next / previous stage · `x` delete (confirm with `y`, `esc` cancels). Rejected/withdrawn are terminal
for `[`/`]`; set them through the edit dialog. Sent stages (applied → offer) show the deadline as muted
"closed 5 Nov", never overdue. Creating directly in a sent stage offers an optional "Applied on" date.

Endpoints: `GET /api/applications?stage=&active_only=`, `POST /api/applications`, `GET|PATCH|DELETE
/api/applications/{id}`, `GET /api/applications/summary?day_key=`, `GET /api/applications/deadlines?days=`.

Pure logic with tests: `pipeline.ts` (`nextStage`, `deadlineLabel`, `updatedLabel`, `sortApplications`,
`toPatch`, form helpers). Display constants: `labels.ts`.
