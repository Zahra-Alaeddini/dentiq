"""Runtime model registry — versioned providers used by the triage pipeline."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.core.config import settings


@dataclass(frozen=True)
class ModelSpec:
    key: str
    role: Literal["llm", "vision", "rules", "retrieval", "literature"]
    provider: str
    version: str
    status: Literal["active", "optional", "disabled"]


def list_models() -> list[ModelSpec]:
    llm_provider = settings.LLM_PROVIDER
    llm_version = {
        "ollama": settings.OLLAMA_MODEL,
        "gemini": settings.GEMINI_MODEL,
        "anthropic": "claude-configured",
        "rules": "deterministic-v1",
        "mock": "deterministic-v1",  # alias for rules
    }.get(llm_provider, "unknown")

    vision_status = "optional"
    try:
        from app.services.vision_service import _find_weights
        vision_status = "active" if _find_weights() else "optional"
    except Exception:
        vision_status = "optional"

    return [
        ModelSpec("llm.primary", "llm", llm_provider, str(llm_version), "active"),
        ModelSpec("vision.oral_diseases", "vision", "mobilenet_v3_small", "1.0", vision_status),
        ModelSpec("rules.red_flag", "rules", "deterministic", "1.0", "active"),
        ModelSpec("retrieval.kg", "retrieval", "keyword_graph", "3.0", "active"),
        ModelSpec(
            "literature.europe_pmc",
            "literature",
            "europe_pmc",
            "live",
            "active" if getattr(settings, "LITERATURE_ENABLED", True) else "disabled",
        ),
    ]


def registry_dict() -> dict:
    return {
        "models": [
            {
                "key": m.key,
                "role": m.role,
                "provider": m.provider,
                "version": m.version,
                "status": m.status,
            }
            for m in list_models()
        ]
    }
