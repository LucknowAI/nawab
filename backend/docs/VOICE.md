# Voice mode

End-to-end voice chat: **mic → STT → agent (WS) → TTS → speaker**. Typed chat is unchanged.

## Architecture

```
FE Voice UI (VoiceRecorderButton / NawabChat / useNawabWS)
  → Next BFF  /api/v1/voice/transcribe|synthesize  (+ /api/ws-token)
  → FastAPI   /api/v1/voice/*  → handlers/voice.py → stt/ | tts/
  → WebSocket /api/v1/chat/ws  → streaming.run_agent_stream(voice_mode=…)
```

| Layer | Role |
| --- | --- |
| FE | Record audio, call BFF STT, send WS `run` with `voice_mode: true`, speak final reply via BFF TTS |
| BFF | Cookie → `Authorization` proxy; mint short-lived WS ticket (JWT never returned to JS) |
| API | Thin routes; JWT required on voice REST |
| Handler / provider | `handlers/voice.py` → `stt/groq_whisper` / `tts` factory (Sarvam) |
| WS / agent | `voice_mode` injects ephemeral `VOICE_MODE_PROMPT` (Devanagari + brevity); stripped before Redis/DB persist |

## Auth

- Voice REST: same JWT as other APIs (HttpOnly cookie or Bearer).
- Browser WS: `GET /api/ws-token` → backend `POST /auth/ws-ticket` (single-use, TTL). Cookie JWT still works for non-browser clients.
- Metrics and list/feedback limits are hardened alongside this work: `/metrics` needs auth, and a list `limit` above `MAX_LIST_LIMIT` is rejected with **422** (not clamped).
- `STT_PROVIDER` is `sarvam` (default) or `groq` (legacy); an unknown value returns **503**. TTS is always Sarvam.

## Voice-mode behavior

- Client sets `"voice_mode": true` on the WS `run` frame after STT.
- Prompt is passed via pydantic-ai `instructions` for that turn only — not stored in history.
- TTS failures are non-fatal (UI keeps the text reply). Missing TTS deps → synthesize **503**.

## Config / limits

Voice needs only `SARVAM_API_KEY`; every other setting has a default in `src/config/settings.py` and can be overridden by env var. Legacy Groq STT needs `STT_PROVIDER=groq` and `GROQ_API_KEY`.

- STT: Groq Whisper (**legacy**, still supported; Sarvam is preferred); MIME/extension allowlist; capped upload read; Urdu→Hindi one-shot retry.
- TTS: Sarvam Bulbul over REST (`SARVAM_API_KEY`); no local model, torch or espeak needed.

## Run locally

```bash
# backend/ — Python 3.12 venv
pip install -r requirements.txt
# Prefer 127.0.0.1:9000 (see frontend .env.example). Set GROQ_API_KEY for STT, SARVAM_API_KEY for TTS.
python main.py
```

Without TTS packages, chat/STT still work; synthesize returns 503.

## Test

```bash
cd backend && pytest -q
# voice: test_voice_transcribe / test_voice_synthesize / test_voice_mode_history
# security: test_security_fixes
# frontend (from frontend/): npx vitest run app/lib/__tests__/tts.test.ts app/hooks/__tests__/useNawabWS.voice.test.tsx
```
