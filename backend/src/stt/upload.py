"""Shared audio-upload validation for STT providers (MIME, filename, size cap)."""

import os

from fastapi import HTTPException, UploadFile

from src.config.settings import settings
from src.utils.util_logger.logger import logger

# Matches frontend MediaRecorder output (VoiceRecorderButton: audio/webm | audio/mp4).
_ALLOWED_STT_MIME_TYPES = frozenset({
    "audio/webm",
    "audio/mp4",
    "audio/mpeg",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/ogg",
    "video/webm",  # some browsers label webm audio this way
    "video/mp4",  # Safari labels MediaRecorder mp4 audio this way
    "audio/x-m4a",
    "audio/flac",
})

# Used to label an upload that arrived without a Content-Type.
_MIME_BY_EXTENSION = {
    ".webm": "audio/webm", ".mp4": "audio/mp4", ".m4a": "audio/mp4", ".mp3": "audio/mpeg",
    ".wav": "audio/wav", ".ogg": "audio/ogg", ".flac": "audio/flac",
}
_ALLOWED_STT_EXTENSIONS = frozenset(_MIME_BY_EXTENSION)


def upstream_failure(status_code: int) -> HTTPException:
    """Map a failed STT provider response: pass a 429 through, call anything else a bad gateway."""
    if status_code == 429:
        return HTTPException(status_code=429, detail="Transcription is busy. Please try again shortly.")
    return HTTPException(status_code=502, detail="Transcription failed. Please try again.")


def _safe_filename(filename: str | None) -> str:
    """Return a basename-only filename; reject path traversal attempts."""
    raw = (filename or "").strip() or "recording.webm"
    # Disallow absolute paths and parent-directory segments.
    if "\x00" in raw or raw.startswith(("/", "\\")) or ".." in raw.replace("\\", "/").split("/"):
        raise HTTPException(status_code=400, detail="Invalid audio file upload.")
    name = os.path.basename(raw.replace("\\", "/"))
    if not name or name in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid audio file upload.")
    ext = os.path.splitext(name)[1].lower()
    if ext and ext not in _ALLOWED_STT_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported audio format.")
    return name


def _normalize_mime(content_type: str | None) -> str:
    if not content_type:
        return ""
    return content_type.split(";", 1)[0].strip().lower()


async def _read_upload_capped(file: UploadFile, max_bytes: int) -> bytes:
    """Read at most max_bytes+1 so oversized uploads never fully buffer in memory."""
    declared = getattr(file, "size", None)
    if isinstance(declared, int) and declared > max_bytes:
        raise HTTPException(status_code=413, detail="Audio file is too large.")

    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail="Audio file is too large.")
    return content


async def read_validated_upload(file: UploadFile) -> tuple[str, str, bytes]:
    """Validate MIME/filename/size and return (safe_name, mime, content). Shared by STT providers."""
    mime = _normalize_mime(file.content_type)
    if mime and mime not in _ALLOWED_STT_MIME_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported audio format.")

    safe_name = _safe_filename(file.filename)
    # If Content-Type was omitted, require a known extension.
    if not mime:
        ext = os.path.splitext(safe_name)[1].lower()
        if ext not in _ALLOWED_STT_EXTENSIONS:
            raise HTTPException(status_code=400, detail="Unsupported audio format.")
        mime = _MIME_BY_EXTENSION[ext]

    try:
        content = await _read_upload_capped(file, settings.MAX_STT_FILE_BYTES)
        if not content:
            raise HTTPException(status_code=400, detail="Empty audio recording.")
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[voice] Failed to read uploaded audio file: {exc}")
        raise HTTPException(status_code=400, detail="Invalid audio file upload.") from exc
    return safe_name, mime, content
