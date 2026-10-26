from __future__ import annotations

from fastapi import APIRouter

from backend.core.module import add_status_route

router = APIRouter()
add_status_route(router, "sessions", "M1", implemented=False)

# M1 endpoints (prefix /api/sessions):
#   POST ""                       start            -> SessionOut (409 if one is running)
#   GET  /current                                  -> SessionOut | null
#   GET  /{id}
#   PATCH /{id}                   update intention/notes
#   POST /{id}/pause, /{id}/resume
#   POST /{id}/distractions       -> DistractionOut
#   POST /current/distractions    (for OS-level hotkeys via Raycast/Shortcuts)
#   POST /{id}/finish             SessionFinish    -> SessionOut
#   GET  /today?day_key=          -> TodaySummary
#   GET  ?start=&end=             -> list[SessionOut]
#   GET  /heatmap?start=&end=     -> list[HourDowCell]
