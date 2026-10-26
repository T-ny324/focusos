"""Public schemas for the agent layer. Proposals are reviewable suggestions, never silent writes."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from backend.core.types import AgentName, ProposalKind, ProposalStatus


class AgentContext(BaseModel):
    """Inputs an agent run receives. Agents read everything else through module services."""

    day_key: str | None = None
    week_key: str | None = None
    block_id: int | None = None
    track_key: str | None = None
    goal: str | None = None  # CurriculumAgent: "learn FPGA DSP basics in 8 weeks"
    extra: dict[str, Any] = Field(default_factory=dict)


class ProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    agent: AgentName
    kind: ProposalKind
    title: str
    summary: str
    payload: dict[str, Any]
    status: ProposalStatus
    created_at: datetime
    decided_at: datetime | None
    applied_at: datetime | None
    error: str | None


class AgentRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent: AgentName
    provider: str
    model: str | None
    prompt_version: str | None
    inputs_summary: str
    output_raw: str | None
    duration_ms: int
    error: str | None
    created_at: datetime
    proposal: ProposalOut | None = None


class RunRequest(BaseModel):
    agent: AgentName
    context: AgentContext = AgentContext()


class DecideRequest(BaseModel):
    accept: bool
    edited_payload: dict[str, Any] | None = None  # I can edit before accepting


class ProviderInfo(BaseModel):
    provider: str
    model: str | None
    available: bool
    detail: str | None = None


class LLMMessage(BaseModel):
    role: str  # system | user | assistant
    content: str


class LLMResponse(BaseModel):
    text: str
    model: str | None
    provider: str
    duration_ms: int
    raw: dict[str, Any] | None = None
