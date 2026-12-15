"""
Agent registry: a simple in-memory map from specialty_key -> agent instance.
This is what makes the system "multi-agent" in practice — the API layer and
the router agent both go through this registry instead of importing a
specific specialist directly.

To add a new specialist later (Phase 6, e.g. ophthalmology):
    from app.agents.ophthalmology.agent import OphthalmologyAgent
    register_agent(OphthalmologyAgent())
"""
from app.agents.base import SpecialistAgent
from app.agents.dental.agent import DentalAgent

_REGISTRY: dict[str, SpecialistAgent] = {}


def register_agent(agent: SpecialistAgent) -> None:
    _REGISTRY[agent.specialty_key] = agent


def get_agent(specialty_key: str) -> SpecialistAgent | None:
    return _REGISTRY.get(specialty_key)


def list_agents() -> list[str]:
    return list(_REGISTRY.keys())


# --- Bootstrap: register all currently implemented agents ---
register_agent(DentalAgent())
