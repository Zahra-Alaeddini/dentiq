from fastapi import APIRouter

from app.api.v1.routes import auth, chat, dental, health, platform, profile, stt

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(dental.router)
api_router.include_router(stt.router)
api_router.include_router(platform.router)
api_router.include_router(profile.router)
api_router.include_router(chat.router)

try:
    from app.api.v1.routes import literature
    api_router.include_router(literature.router)
except Exception as exc:  # noqa: BLE001
    import logging
    logging.getLogger(__name__).warning("literature router not loaded: %s", exc)
