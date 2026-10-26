from __future__ import annotations

from fastapi import APIRouter

from backend.core.module import add_status_route

router = APIRouter()
add_status_route(router, "review", "M1", implemented=False)

# M1 endpoints (prefix /api/review):
#   GET  /day?day_key=          -> DayReviewOut
#   POST /day/morning           MorningPlanRequest -> DayReviewOut
#   POST /day/shutdown          ShutdownRequest -> DayReviewOut
#   GET  /recent?days=14        -> list[DayReviewOut]
# M3:
#   GET  /week?week_key=        -> WeeklySummaryOut
#   POST /week/complete         WeeklyTargetsRequest -> WeeklyReviewOut
