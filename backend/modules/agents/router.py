from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query

from backend.core.db import SessionDep
from backend.core.module import add_status_route
from backend.core.types import AgentName, ProposalStatus
from backend.modules.agents import schemas
from backend.modules.agents.service import (
    AgentInputError,
    AgentNotAvailableError,
    AgentsService,
    ProposalNotFoundError,
    ProposalStateError,
)

router = APIRouter()
add_status_route(router, "agents", "M1", implemented=True)

Limit = Annotated[int, Query(ge=1, le=500)]


@router.get("/provider", response_model=schemas.ProviderInfo)
def provider_info(session: SessionDep) -> schemas.ProviderInfo:
    return AgentsService(session).provider_info()


@router.post("/run", response_model=schemas.AgentRunOut, status_code=201)
def run_agent(body: schemas.RunRequest, session: SessionDep) -> schemas.AgentRunOut:
    """Synchronous (the manual 'ask the coach' button; a slow local model is acceptable here)."""
    try:
        return AgentsService(session).run(body)
    except AgentNotAvailableError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except AgentInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/runs", response_model=list[schemas.AgentRunOut])
def list_runs(
    session: SessionDep, agent: AgentName | None = None, limit: Limit = 50
) -> list[schemas.AgentRunOut]:
    return AgentsService(session).list_runs(agent=agent, limit=limit)


@router.get("/proposals", response_model=list[schemas.ProposalOut])
def list_proposals(
    session: SessionDep,
    status: ProposalStatus | Literal["all"] = ProposalStatus.PROPOSED,
    limit: Limit = 50,
) -> list[schemas.ProposalOut]:
    """`status=all` lists every proposal regardless of state."""
    wanted = None if status == "all" else status
    return AgentsService(session).list_proposals(status=wanted, limit=limit)


@router.post("/proposals/{proposal_id}/decide", response_model=schemas.ProposalOut)
def decide(
    proposal_id: int, body: schemas.DecideRequest, session: SessionDep
) -> schemas.ProposalOut:
    try:
        return AgentsService(session).decide(proposal_id, body)
    except ProposalNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProposalStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
