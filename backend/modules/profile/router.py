from __future__ import annotations

from fastapi import APIRouter

from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.modules.profile import schemas
from backend.modules.profile.service import ProfileService

router = APIRouter()
add_status_route(router, "profile", "M3", implemented=False)


@router.get("/best-hours", response_model=schemas.BestHours)
def best_hours(session: SessionDep) -> schemas.BestHours:
    return ProfileService(session).best_hours()


# M3 endpoints: GET /overview?weeks=, /daily?start=&end=, /heatmap, /estimation, /skips,
#               /avoided, /radar,
#               /trends, /manual; POST /manual/regenerate; POST /rebuild
