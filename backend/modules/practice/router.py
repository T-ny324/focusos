from __future__ import annotations

from fastapi import APIRouter

from backend.core.module import add_status_route

router = APIRouter()
add_status_route(router, "practice", "M1", implemented=False)

# M1 endpoints (prefix /api/practice):
#   POST /questions                 QuestionCreate -> QuestionOut
#   GET  /questions?start=&end=&kind=&limit=
#   PUT  /questions/{id}, DELETE /questions/{id}
#   GET  /quick-defaults?kind=      -> QuickDefaults
#   GET  /tags?prefix=&kind=        -> list[str]
#   GET  /today?day_key=            -> TodayPractice
#   GET  /topics?start=&end=        -> list[TopicStat]
#   GET  /trend?weeks=12            -> list[AccuracyTrendPoint]
# M2 endpoints:
#   GET  /reviews/due?day_key=      -> list[ReviewItemOut]
#   POST /reviews/{id}              ReviewRequest -> ReviewItemOut
#   POST /questions/{id}/enqueue    -> ReviewItemOut
