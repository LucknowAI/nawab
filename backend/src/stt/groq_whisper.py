"""Groq Whisper STT — language-agnostic first pass with one Hindi retry on Urdu."""

import time

import httpx
from fastapi import HTTPException, UploadFile

from src.config.settings import settings
from src.stt.upload import read_validated_upload
from src.utils.util_logger.logger import logger

_WHISPER_PROMPT = (
    "लखनऊ, वाराणसी, कानपुर, अवध, अवधी, भोजपुरी, हिंदी, हिंदुस्तानी, भैया, कैसे हो, कहाँ है, "
    "कितना है, आज, मौसम, हजरतगंज, गोमती नगर, चौक, अमीनाबाद, मेट्रो, एयरपोर्ट, kebab, metro, "
    "airport, Lucknow, Hazratganj, Gomti Nagar, Hinglish"
)

def _is_urdu_language(language: str | None) -> bool:
    """True when Whisper reports Urdu as ISO code or verbose language name."""
    normalized = (language or "").strip().lower()
    return normalized in {"ur", "urdu"}


async def transcribe_audio(file: UploadFile, user_id: int) -> dict:
    """
    Accepts an audio file upload, transcribes it using Groq's Whisper API,
    and returns the transcribed text and metadata.
    """
    del user_id  # reserved for future per-user quotas/audit
    if not settings.GROQ_API_KEY:
        raise HTTPException(
            status_code=500,
            detail="GROQ_API_KEY is not configured on the backend.",
        )

    safe_name, mime, content = await read_validated_upload(file)

    files = {
        "file": (safe_name, content, mime),
    }

    # First pass is language-agnostic so English can detect as en.
    data = {
        "model": "whisper-large-v3",
        "prompt": _WHISPER_PROMPT,
        "response_format": "verbose_json",
        "temperature": "0",
    }

    headers = {"Authorization": f"Bearer {settings.GROQ_API_KEY}"}
    start_time = time.time()

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                settings.GROQ_TRANSCRIPTION_URL,
                headers=headers,
                data=data,
                files=files,
            )

            if not response.is_success:
                logger.error(
                    f"[voice] Groq API transcription failed: "
                    f"status={response.status_code} body={response.text}"
                )
                raise HTTPException(
                    status_code=502,
                    detail="Transcription failed. Please try again.",
                )

            result = response.json()
            transcript = result.get("text", "").strip()
            language = result.get("language", "unknown")
            duration = result.get("duration", 0.0)

            # Urdu mis-detect of Hindi/Hinglish: one Hindi-forced retry only.
            if _is_urdu_language(language):
                logger.info(
                    "[voice] Whisper detected Urdu; retrying transcription with language=hi"
                )
                retry_data = {**data, "language": "hi"}
                retry_response = await client.post(
                    settings.GROQ_TRANSCRIPTION_URL,
                    headers=headers,
                    data=retry_data,
                    files=files,
                )
                if not retry_response.is_success:
                    logger.error(
                        f"[voice] Groq API Hindi retry failed: "
                        f"status={retry_response.status_code} body={retry_response.text}"
                    )
                    raise HTTPException(
                        status_code=502,
                        detail="Transcription failed. Please try again.",
                    )
                result = retry_response.json()
                transcript = result.get("text", "").strip()
                language = result.get("language", "hi")
                duration = result.get("duration", duration)

        duration_ms = int((time.time() - start_time) * 1000)
        logger.info(
            f"[voice] Transcribed language={language} duration_sec={duration} "
            f"in duration_ms={duration_ms}ms"
        )

        return {
            "text": transcript,
            "language": language,
            "provider": "groq",
            "duration_ms": duration_ms,
        }

    except httpx.RequestError as exc:
        logger.error(f"[voice] Network error while contacting Groq: {exc}")
        raise HTTPException(
            status_code=503,
            detail="Transcription service is currently unreachable.",
        ) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"[voice] Unexpected transcription failure: {exc}")
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred during transcription.",
        ) from exc
