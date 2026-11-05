from __future__ import annotations

from fastapi import APIRouter

from backend.core.module import add_status_route

router = APIRouter()
add_status_route(router, "tutor", "M2.5", implemented=False)
