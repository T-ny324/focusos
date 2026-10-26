from __future__ import annotations

from fastapi import APIRouter

from backend.core.module import add_status_route

router = APIRouter()
add_status_route(router, "planner", "M1", implemented=False)

# M1 endpoints (prefix /api/planner):
#   GET  /plan?day_key=              -> PlanOut | null
#   PUT  /plan                       PlanSave -> PlanOut
#   GET  /next?day_key=              -> NextBlock
#   POST /blocks/{id}/start          -> BlockOut (+ starts a session)
#   POST /blocks/{id}/skip           SkipRequest -> BlockOut
#   POST /blocks/{id}/smallest       SmallestNextAction -> BlockOut
#   GET  /mvd?day_key=               -> MvdStatus
#   GET  /stats?start=&end=          -> CompletionStats
# M2:
#   POST /generate                   GenerateRequest -> PlanOut (draft)
