"""Sarvam Saaras STT over REST (clips up to 30 s)."""

import time

import httpx
from fastapi import HTTPException, UploadFile

from src.config.settings import settings
from src.stt.upload import read_validated_upload
from src.utils.util_logger.logger import logger

# Shared across requests so the TLS handshake is paid once, not per turn.
_client = httpx.AsyncClient(timeout=30.0)


async def transcribe_audio(file: UploadFile, user_id: int) -> dict:
    """Transcribe an uploaded clip via Sarvam Saaras; same return shape as the Groq module."""
    del user_id  # reserved for future per-user quotas/audit
    if not settings.SARVAM_API_KEY:
        raise HTTPException(
            status_code=500,
            detail="SARVAM_API_KEY is not configured on the backend.",
        )

    safe_name, mime, content = await read_validated_upload(file)
    data = {
        "model": settings.SARVAM_STT_MODEL,
        "mode": settings.SARVAM_STT_MODE,
        "language_code": settings.SARVAM_STT_LANGUAGE,
    }
    start_time = time.time()

    try:
        response = await _client.post(
            settings.SARVAM_STT_URL,
            headers={"api-subscription-key": settings.SARVAM_API_KEY},
            data=data,
            files={"file": (safe_name, content, mime)},
        )
    except httpx.RequestError as exc:
        logger.error(f"[voice] Network error while contacting Sarvam: {exc}")
        raise HTTPException(
            status_code=503,
            detail="Transcription service is currently unreachable.",
        ) from exc

    if not response.is_success:
        logger.error(
            f"[voice] Sarvam STT failed: status={response.status_code} body={response.text}"
        )
        raise HTTPException(status_code=502, detail="Transcription failed. Please try again.")

    result = response.json()
    duration_ms = int((time.time() - start_time) * 1000)
    language = result.get("language_code") or "unknown"
    logger.info(f"[voice] Sarvam transcribed language={language} in duration_ms={duration_ms}ms")
    return {
        "text": (result.get("transcript") or "").strip(),
        "language": language,
        "provider": "sarvam",
        "duration_ms": duration_ms,
    }
