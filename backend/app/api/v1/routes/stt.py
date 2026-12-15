"""STT upload endpoint."""
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.api.deps import get_current_user
from app.models.models import User
from app.services.stt_service import transcribe_audio

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/stt", tags=["stt"])


@router.post("/transcribe")
async def transcribe(
    file: UploadFile = File(...),
    language: str = Form(default="en"),
    current_user: User = Depends(get_current_user),
):
    """
    Accept an audio blob (webm/wav/mp3/ogg) and return `{ transcript: str }`.
    Requires WHISPER_API_KEY. Browser Web Speech API is preferred for MVP.
    """
    data = await file.read()
    if len(data) > 12 * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Audio max 12MB")
    if len(data) < 100:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Audio too short")

    try:
        text = await transcribe_audio(
            data,
            filename=file.filename or "audio.webm",
            language_hint=language,
        )
    except RuntimeError as exc:
        logger.warning("STT error for user %s: %s", current_user.id, exc)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except Exception as exc:
        logger.exception("STT unexpected failure")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Transcription failed") from exc

    return {"transcript": text}
