"""Deep health for operations monitoring."""
from fastapi import APIRouter
import httpx
from sqlalchemy import text

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.agents.dental.knowledge_base import get_kg_stats

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check():
    checks: dict = {"api": "ok"}

    # DB
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:
        checks["database"] = f"error:{type(exc).__name__}"

    # KG
    try:
        checks["knowledge_graph"] = get_kg_stats()
    except Exception as exc:
        checks["knowledge_graph"] = {"loaded": False, "error": str(exc)}

    # LLM provider
    checks["llm_provider"] = settings.LLM_PROVIDER
    if settings.LLM_PROVIDER == "ollama":
        base = (settings.OLLAMA_BASE_URL or "").rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.get(f"{base}/api/tags")
            checks["ollama"] = "ok" if r.status_code < 400 else f"http_{r.status_code}"
            checks["ollama_model"] = settings.OLLAMA_MODEL
        except Exception:
            checks["ollama"] = "unreachable"
    elif settings.LLM_PROVIDER in ("rules", "mock"):
        checks["llm"] = "rules_engine"
    else:
        checks["llm"] = settings.LLM_PROVIDER

    checks["literature_enabled"] = bool(getattr(settings, "LITERATURE_ENABLED", False))
    status = "ok" if checks.get("database") == "ok" else "degraded"
    return {"status": status, "checks": checks}



@router.get("/models")
async def models_registry():
    """Active inference stack for operators and audits."""
    from app.models_runtime.registry import registry_dict
    return registry_dict()
