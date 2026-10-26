"""Agent registry. M1: CoachAgent. M4 adds planner, review, profiler and curriculum."""

from __future__ import annotations

from functools import cache

from backend.core.types import AgentName
from backend.modules.agents.agents.base import Agent, AgentInputError, ProposalDraft
from backend.modules.agents.agents.coach import CoachAgent

__all__ = ["Agent", "AgentInputError", "CoachAgent", "ProposalDraft", "agent_registry"]


@cache
def agent_registry() -> dict[AgentName, Agent]:
    """Built once (prompts are read from disk here). Agents are stateless."""
    return {AgentName.COACH: CoachAgent()}
