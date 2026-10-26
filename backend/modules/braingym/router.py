from __future__ import annotations

from fastapi import APIRouter

from backend.core.module import add_status_route

router = APIRouter()
add_status_route(router, "braingym", "M2", implemented=False)

# M2 endpoints (prefix /api/braingym):
#   POST /solves, GET /solves?event=&limit=, DELETE /solves/{id}, GET /solves/stats?event=
#   GET/POST /algorithms, PUT /algorithms/{id}
#   POST /chess, GET /chess?limit=, GET /chess/summary
