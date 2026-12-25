"""Sarvam Bulbul TTS over REST. Returns a WAV; no local model or espeak needed."""

from __future__ import annotations

import base64
from functools import lru_cache

import httpx

from src.config.settings import settings
from src.utils.util_logger.logger import logger



class TTSUnavailableError(RuntimeError):
    """Raised when speech synthesis cannot be used (no key, service unreachable)."""


class SarvamTTSProvider:
    content_type = "audio/wav"

    def __init__(self) -> None:
        if not settings.SARVAM_API_KEY:
            raise TTSUnavailableError("SARVAM_API_KEY is not configured.")
        # One keep-alive client for the process; synthesize() runs in worker threads.
        self._client = httpx.Client(
            timeout=30.0,
            headers={"api-subscription-key": settings.SARVAM_API_KEY},
        )

    def synthesize(self, text: str) -> bytes:
        cleaned = (text or "").strip()
        if not cleaned:
            raise ValueError("Text is empty.")

        try:
            response = self._client.post(
                settings.SARVAM_TTS_URL,
                json={
                    "text": cleaned,
                    "language_code": settings.SARVAM_TTS_LANGUAGE,
                    "model": settings.SARVAM_TTS_MODEL,
                    "speaker": settings.SARVAM_TTS_SPEAKER,
                    "pace": settings.SARVAM_TTS_PACE,
                    "speech_sample_rate": settings.SARVAM_TTS_SPEECH_SAMPLE_RATE,
                    "output_audio_codec": "wav",
                },
            )
        except httpx.RequestError as exc:
            logger.error("[tts] Sarvam unreachable: %s", exc)
            raise TTSUnavailableError("Speech service is currently unreachable.") from exc

        if not response.is_success:
            logger.error("[tts] Sarvam failed: status=%s body=%s", response.status_code, response.text)
            raise RuntimeError("Speech synthesis failed.")

        audios = response.json().get("audios") or []
        if not audios:
            raise RuntimeError("Speech synthesis produced no audio.")
        try:
            return base64.b64decode(audios[0])
        except ValueError as exc:  # binascii.Error — a bad upstream payload, not a bad request
            raise RuntimeError("Speech synthesis failed.") from exc


@lru_cache(maxsize=1)
def get_tts_provider() -> SarvamTTSProvider:
    """One shared client; a failed construction is not cached."""
    return SarvamTTSProvider()
