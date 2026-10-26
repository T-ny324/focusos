from __future__ import annotations

from fastapi import APIRouter

from backend.core.module import add_status_route

router = APIRouter()
add_status_route(router, "agents", "M1", implemented=False)

# M1 endpoints (prefix /api/agents):
#   GET  /provider                  -> ProviderInfo
#   POST /run                       RunRequest -> AgentRunOut (202 + run id when async)
#   GET  /runs?agent=&limit=        -> list[AgentRunOut]
#   GET  /proposals?status=         -> list[ProposalOut]
#   POST /proposals/{id}/decide     DecideRequest -> ProposalOut
