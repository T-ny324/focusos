# features/practice

Question log for probability / brainteasers / LeetCode against `backend/modules/practice`
(`types.ts` mirrors its `schemas.py`). Friction budget: log a question in < 20 s, keyboard only.

Public exports (`index.ts`): `PracticePage`, `QuickLogForm({ onLogged?, autoFocus?, editing? })`,
`QuickLogDialog({ open, onClose, editing? })`, `QuickLogHotkey` (global `q`), `usePracticeToday(dayKey?)`.

Hotkeys (group "Practice"): `q` opens the quick-log dialog; `alt+s` / `alt+f` / `alt+h` set the
outcome while in the form (matched by key code too, so they work on a Mac). Enter in any
single-line field logs; `mod+enter` logs from the insight textarea.

Pure logic with tests: `topics.ts` (tag normalisation, mirrors `topics.py`), `stats.ts`
(ISO weeks, trend pivot, minutes parsing, formatting).
