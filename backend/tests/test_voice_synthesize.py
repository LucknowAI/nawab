"""TTS endpoint tests — mocked provider, no model download."""

import asyncio
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from fastapi.testclient import TestClient
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api.voice import voice_router
from src.auth.jwt_utils import get_current_user_id
from src.handlers.voice import SynthesizeRequest, synthesize
from src.schemas.response import fail
from src.tts.sarvam import TTSUnavailableError


def test_synthesize_rejects_empty_text():
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(synthesize("   "))
    assert exc_info.value.status_code == 400


def test_synthesize_returns_wav_from_provider():
    fake_wav = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 8
    mock_provider = MagicMock()
    mock_provider.synthesize.return_value = fake_wav
    mock_provider.content_type = "audio/wav"

    with patch("src.handlers.voice.get_tts_provider", return_value=mock_provider):
        wav, content_type = asyncio.run(synthesize("नमस्ते, मैं नवाब हूँ।"))

    assert wav == fake_wav
    assert content_type == "audio/wav"
    mock_provider.synthesize.assert_called_once_with("नमस्ते, मैं नवाब हूँ।")


def test_synthesize_unavailable_returns_503():
    mock_provider = MagicMock()
    mock_provider.synthesize.side_effect = TTSUnavailableError(
        "TTS dependencies are not installed."
    )

    with patch("src.handlers.voice.get_tts_provider", return_value=mock_provider):
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(synthesize("नमस्ते"))

    assert exc_info.value.status_code == 503


def _voice_app() -> FastAPI:
    app = FastAPI()

    @app.exception_handler(StarletteHTTPException)
    async def _http_exc(_request, exc: StarletteHTTPException):
        return fail(exc.detail, exc.status_code)

    app.include_router(voice_router, prefix="/api/v1")
    return app


def test_synthesize_unauthenticated_returns_401():
    client = TestClient(_voice_app())
    response = client.post(
        "/api/v1/voice/synthesize",
        json={"text": "नमस्ते"},
    )
    assert response.status_code == 401


def test_synthesize_authenticated_returns_raw_wav():
    fake_wav = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 8
    mock_provider = MagicMock()
    mock_provider.synthesize.return_value = fake_wav
    mock_provider.content_type = "audio/wav"

    app = _voice_app()
    app.dependency_overrides[get_current_user_id] = lambda: 42

    with patch("src.handlers.voice.get_tts_provider", return_value=mock_provider):
        client = TestClient(app)
        response = client.post(
            "/api/v1/voice/synthesize",
            json={"text": "नमस्ते"},
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/wav")
    assert response.content == fake_wav
    assert isinstance(response, Response) or response.content == fake_wav


def test_synthesize_authenticated_via_bearer_header(monkeypatch):
    monkeypatch.setattr("src.auth.jwt_utils.settings.JWT_SECRET", "test-secret")
    monkeypatch.setattr("src.auth.jwt_utils.settings.JWT_ALGORITHM", "HS256")

    fake_wav = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 8
    mock_provider = MagicMock()
    mock_provider.synthesize.return_value = fake_wav
    mock_provider.content_type = "audio/wav"

    from src.auth.jwt_utils import create_access_token

    token = create_access_token({"sub": "99"})
    app = _voice_app()

    with patch("src.handlers.voice.get_tts_provider", return_value=mock_provider):
        client = TestClient(app)
        response = client.post(
            "/api/v1/voice/synthesize",
            json={"text": "नमस्ते"},
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 200
    assert response.content == fake_wav
    assert response.headers["content-type"].startswith("audio/wav")


def test_synthesize_authenticated_via_cookie(monkeypatch):
    monkeypatch.setattr("src.auth.jwt_utils.settings.JWT_SECRET", "test-secret")
    monkeypatch.setattr("src.auth.jwt_utils.settings.JWT_ALGORITHM", "HS256")

    fake_wav = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 8
    mock_provider = MagicMock()
    mock_provider.synthesize.return_value = fake_wav
    mock_provider.content_type = "audio/wav"

    from src.auth.jwt_utils import create_access_token

    token = create_access_token({"sub": "77"})
    app = _voice_app()

    with patch("src.handlers.voice.get_tts_provider", return_value=mock_provider):
        client = TestClient(app)
        client.cookies.set("access_token", token)
        response = client.post(
            "/api/v1/voice/synthesize",
            json={"text": "नमस्ते"},
        )

    assert response.status_code == 200
    assert response.content == fake_wav


def test_synthesize_request_model():
    body = SynthesizeRequest(text="hello")
    assert body.text == "hello"


def test_synthesize_request_rejects_oversized_text():
    with pytest.raises(ValueError):
        SynthesizeRequest(text="a" * 2001)
