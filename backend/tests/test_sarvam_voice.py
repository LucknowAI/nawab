"""Sarvam STT/TTS provider tests — mocked HTTP, no network or key needed."""

import asyncio
import base64
import io
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from src.handlers import voice as handler
from src.stt import sarvam as stt
from src.tts.base import TTSUnavailableError
from src.tts.factory import get_tts_provider, reset_tts_provider
from src.tts.sarvam import SarvamTTSProvider


def _upload() -> UploadFile:
    return UploadFile(
        file=io.BytesIO(b"RIFFfake"),
        filename="clip.wav",
        headers=Headers({"content-type": "audio/wav"}),
    )


def _resp(payload: dict, ok: bool = True, status: int = 200) -> MagicMock:
    r = MagicMock()
    r.is_success = ok
    r.status_code = status
    r.text = "err"
    r.json.return_value = payload
    return r


@pytest.fixture(autouse=True)
def _reset():
    reset_tts_provider()
    yield
    reset_tts_provider()


def test_stt_posts_to_sarvam_and_maps_response(monkeypatch):
    monkeypatch.setattr(stt.settings, "SARVAM_API_KEY", "k", raising=False)
    client = MagicMock()
    client.post = AsyncMock(
        return_value=_resp({"transcript": " नमस्ते ", "language_code": "hi-IN"})
    )
    with patch.object(stt, "_client", client):
        result = asyncio.run(stt.transcribe_audio(_upload(), 1))

    assert result["text"] == "नमस्ते"
    assert result["language"] == "hi-IN"
    assert result["provider"] == "sarvam"
    kwargs = client.post.call_args.kwargs
    assert kwargs["headers"] == {"api-subscription-key": "k"}
    assert kwargs["data"]["model"] == "saaras:v4"


def test_stt_requires_key(monkeypatch):
    monkeypatch.setattr(stt.settings, "SARVAM_API_KEY", "", raising=False)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(stt.transcribe_audio(_upload(), 1))
    assert exc.value.status_code == 500


def test_stt_upstream_error_is_502(monkeypatch):
    monkeypatch.setattr(stt.settings, "SARVAM_API_KEY", "k", raising=False)
    client = MagicMock()
    client.post = AsyncMock(return_value=_resp({}, ok=False, status=429))
    with patch.object(stt, "_client", client):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(stt.transcribe_audio(_upload(), 1))
    assert exc.value.status_code == 502


def test_handler_switches_stt_provider(monkeypatch):
    monkeypatch.setattr(handler.settings, "STT_PROVIDER", "sarvam", raising=False)
    with patch(
        "src.stt.sarvam.transcribe_audio", new=AsyncMock(return_value={"provider": "sarvam"})
    ):
        assert asyncio.run(handler.transcribe(_upload(), 1))["provider"] == "sarvam"


def test_tts_decodes_first_audio(monkeypatch):
    monkeypatch.setattr("src.tts.sarvam.settings.SARVAM_API_KEY", "k", raising=False)
    wav = b"RIFF....WAVE"
    provider = SarvamTTSProvider()
    provider._client = MagicMock()
    provider._client.post.return_value = _resp(
        {"audios": [base64.b64encode(wav).decode()]}
    )
    assert provider.synthesize("नमस्ते") == wav
    body = provider._client.post.call_args.kwargs["json"]
    assert body["output_audio_codec"] == "wav"
    assert body["model"] == "bulbul:v4-flash"


def test_tts_empty_text_and_upstream_error(monkeypatch):
    monkeypatch.setattr("src.tts.sarvam.settings.SARVAM_API_KEY", "k", raising=False)
    provider = SarvamTTSProvider()
    with pytest.raises(ValueError):
        provider.synthesize("  ")
    provider._client = MagicMock()
    provider._client.post.return_value = _resp({}, ok=False, status=400)
    with pytest.raises(RuntimeError):
        provider.synthesize("hi")


def test_factory_sarvam_needs_key(monkeypatch):
    monkeypatch.setattr("src.tts.factory.settings.TTS_PROVIDER", "sarvam", raising=False)
    monkeypatch.setattr("src.tts.sarvam.settings.SARVAM_API_KEY", "", raising=False)
    with pytest.raises(TTSUnavailableError):
        get_tts_provider()
