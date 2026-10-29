# features/practice

Question log for probability / brainteasers / LeetCode against `backend/modules/practice`
(`types.ts` mirrors its `schemas.py`). Friction budget: log a question in < 20 s, keyboard only.

Public exports (`index.ts`): `PracticePage`, `QuickLogForm({ onLogged?, autoFocus?, editing? })`,
`QuickLogDialog({ open, onClose, editing? })`, `QuickLogHotkey` (global `q`), `usePracticeToday(dayKey?)`,
`ReviewDialog({ open, onClose })`, `useReviewSummary()`, `useDueReviews(dayKey?, limit?)` and the review types.

Review mode (M2, `ReviewDialog` + `ReviewQueueCard`, logic in `reviews.ts`): `r` opens it from the Practice
page; in the dialog `space` reveals the insight (automatic if none), `1–4` rate again/hard/good/easy,
`enter` rates good (reveals first when hidden), `x` twice within 2 s removes the item ("I know this"; a single
press only arms it), `esc` closes. Rating drops the item from the local queue at once and rating keys are
ignored while a mutation (including its refetch) is pending, so an item can never be rated twice. `r` is off
while the edit dialog is open.
Questions table: ↻ marks queued rows, the ↻ button enqueues.

Hotkeys (group "Practice"): `q` opens the quick-log dialog; `alt+s` / `alt+f` / `alt+h` set the
outcome while in the form (matched by key code too, so they work on a Mac). Enter in any
single-line field logs; `mod+enter` logs from the insight textarea.

The insight field renders `$x$` / `$$…$$` as maths (KaTeX, bundled locally) and `` `code` `` in
monospace, both in the day's table and as a live preview under the textarea. Syntax rules live in
`lib/richtext.ts` (tested); rendering in `components/ui/MathText.tsx`.

Pure logic with tests: `topics.ts` (tag normalisation, mirrors `topics.py`), `stats.ts`
(ISO weeks, trend pivot, minutes parsing, formatting), `reviews.ts` (key→result, interval and
progress text).
