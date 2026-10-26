from __future__ import annotations

from fastapi import APIRouter

from backend.core.module import add_status_route

router = APIRouter()
add_status_route(router, "applications", "M2", implemented=False)

# M2 endpoints (prefix /api/applications):
#   GET ""?stage=&active_only=, POST "", PATCH /{id}, DELETE /{id}
#   GET /summary, GET /deadlines?days=
