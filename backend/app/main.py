from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import time
from collections import defaultdict

from sqlalchemy import select

from app.api.v1.api import api_router
from app.core.config import settings
from app.core.database import AsyncSessionLocal

app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "Multi-agent medical decision-support platform. "
        "Phase 1-2 scope: platform foundation + Dental Agent (text). "
        "See docs/ARCHITECTURE.md for the full roadmap."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_PREFIX)

# Simple in-memory rate limit (per IP) — fine for single-node 16GB deploy
_RATE: dict[str, list[float]] = defaultdict(list)
_RATE_MAX = 60  # requests
_RATE_WINDOW = 60  # seconds


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        ip = request.client.host if request.client else "unknown"
        now = time.time()
        hits = [t for t in _RATE[ip] if now - t < _RATE_WINDOW]
        if len(hits) >= _RATE_MAX:
            return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
        hits.append(now)
        _RATE[ip] = hits
    import uuid as _uuid
    req_id = request.headers.get("X-Request-ID") or str(_uuid.uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response



@app.on_event("startup")
async def seed_registered_agents():
    """
    Defensive self-healing: ensure every agent implemented in code
    (see app.agents.registry) has a matching row in the `agents` table,
    regardless of whether database/schema.sql's seed INSERT ran. Without
    this, a missing row causes every /dental/cases request to fail with
    "Dental agent not seeded in DB".
    """
    from app.agents.registry import list_agents
    from app.models.models import Agent as AgentModel

    async with AsyncSessionLocal() as session:
        for specialty_key in list_agents():
            existing = await session.execute(
                select(AgentModel).where(AgentModel.specialty_key == specialty_key)
            )
            if existing.scalar_one_or_none() is None:
                session.add(
                    AgentModel(
                        specialty_key=specialty_key,
                        display_name_en=specialty_key.capitalize(),
                        supported_inputs=["text", "image", "audio"],
                    )
                )
        await session.commit()


@app.get("/")
async def root():
    return {
        "name": settings.APP_NAME,
        "status": "running",
        "docs": "/docs",
        "supported_languages": settings.SUPPORTED_LANGUAGES,
    }
