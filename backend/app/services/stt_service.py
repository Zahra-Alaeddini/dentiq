"""
Speech-to-text service.

Providers:
  - whisper_api: OpenAI-compatible Whisper endpoint (OPENAI_API_KEY or WHISPER_API_KEY)
  - browser:    client-side only (no server call) — used by frontend Web Speech API
  - none:       disabled

Audio is reduced to text and fed into the same Dental Agent text pipeline.
"""
from __future__ import annotations

import logging
import tempfile
from pathlib import Path

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

# Map app locales → Whisper language codes
_LANG_MAP = {"en": "en", "fa": "fa", "ar": "ar"}


async def transcribe_audio(
    audio_bytes: bytes,
    filename: str = "audio.webm",
    language_hint: str | None = None,
) -> str:
    """
    Transcribe audio bytes to plain text.
    Raises RuntimeError on configuration / API failure.
    """
    if not audio_bytes:
        raise ValueError("Empty audio payload")

    key = (settings.WHISPER_API_KEY or "").strip()
    if not key:
        raise RuntimeError(
            "STT not configured. Set WHISPER_API_KEY (OpenAI key) in backend/.env, "
            "or use browser speech recognition in the UI."
        )

    lang = _LANG_MAP.get((language_hint or "").lower(), None)

    # OpenAI Audio Transcriptions API
    url = "https://api.openai.com/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {key}"}

    # Write to temp file for multipart (httpx needs a file-like name)
    suffix = Path(filename).suffix or ".webm"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        data = {"model": "whisper-1"}
        if lang:
            data["language"] = lang

        async with httpx.AsyncClient(timeout=60.0) as client:
            with open(tmp_path, "rb") as f:
                files = {"file": (filename, f, "application/octet-stream")}
                response = await client.post(url, headers=headers, data=data, files=files)

        if response.status_code >= 400:
            logger.error("Whisper HTTP %s: %s", response.status_code, response.text[:500])
            raise RuntimeError(f"STT failed: HTTP {response.status_code}")

        payload = response.json()
        text = (payload.get("text") or "").strip()
        if not text:
            raise RuntimeError("STT returned empty transcript")
        return text
    finally:
        try:
            Path(tmp_path).unlink(missing_ok=True)
        except OSError:
            pass
