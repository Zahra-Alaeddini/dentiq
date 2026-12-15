"""Specialty router — selects specialist agent from case content.

Current production deployment is dental-first. The router remains the extension
point for multi-specialty expansion without changing the HTTP surface.
"""
from __future__ import annotations

from app.agents.base import AgentInput
from app.agents.registry import get_agent


async def route_to_specialist(agent_input: AgentInput, specialty_hint: str | None = None):
    key = (specialty_hint or "dental").lower().strip()
    agent = get_agent(key)
    if agent is None:
        agent = get_agent("dental")
    if agent is None:
        raise RuntimeError("No specialist agent registered")
    return await agent.analyze(agent_input)
