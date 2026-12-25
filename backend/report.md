# Nawab AI Voice Feature: QA Report

Repo: `/workspace/nawab-voice-qa`, branch `priyanshu/voice-feature` (diff `origin/main...HEAD`: 5 commits, 69 files, +4676/-297).
No writes were made to GitHub. The repo has no uncommitted changes (`git status` clean at the end).

## 1. Executive summary

**Verdict: SHIP WITH FIXES.** The voice happy path works end to end in a real browser. That means mic, transcribe, WebSocket run with `voice_mode`, streamed text, sentence-chunked synthesis, and audio playback. Auth hardening (cookie, ws-ticket) also works. But several robustness and security defects need fixing before production. The most serious are:
- A malformed WebSocket frame wedges the connection.
- The frontend reconnects forever on auth failure.
- Reconnecting mid-run leaves the UI locked.
- One IP-keyed rate limiter is shared by every user behind the Next.js proxy.
- OTP verification can be locked out by an attacker.
- The sample env ships an insecure cookie default.

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 7 |
| Medium | 17 |
| Low | 11 |
| Minor | 6 |

Checks executed: 111 backend (live HTTP/WS) + 14 Next-proxy E2E + 45 frontend (vitest) + 5 Playwright scenarios = 175, plus the existing suites (backend 153 passed/3 skipped/2 xfailed; frontend 31 passed; tsc OK; eslint 5 errors/2 warnings).

## 2. Architecture map

```mermaid
flowchart LR
  B[Browser: VoiceRecorderButton + useNawabWS] -->|multipart audio| NP[Next proxy /api/v1/voice/transcribe]
  NP --> BE[FastAPI /api/v1/voice/transcribe]
  BE --> STT{STT_PROVIDER groq or sarvam}
  STT --> TXT[text]
  TXT --> B
  B -->|GET /api/ws-token| WT[Next ws-token route] --> BE2[/auth/ws-ticket + Redis/]
  B -->|WS direct to backend: auth frame ticket/JWT, then run voice_mode=true| WS[api/ws.py]
  WS --> AG[pydantic-ai agent + voice system prompt] -->|token stream| B
  B -->|sentence chunks| NS[Next proxy /voice/synthesize] --> BS[FastAPI /voice/synthesize] --> TTS{TTS_PROVIDER kokoro or sarvam}
  TTS -->|WAV| B --> AUD[shared audio element]
```

Key modules:
- Backend: `api/ws.py`, `api/voice.py`, `handlers/voice.py`, `stt/*`, `tts/*`, `middleware/ws_limits.py`, `handlers/auth.py`, `handlers/chat.py`, `handlers/streaming.py`.
- Frontend: `hooks/useNawabWS.ts`, `components/VoiceRecorderButton.tsx`, `NawabChat.tsx`, `lib/proxy.ts`, `lib/tts.ts`, `api/*` proxy routes.

## 3. Environment and substitutions

- Python 3.12 venv in `backend/.venv`. `requirements.txt` leaves `pydantic_ai` unpinned and resolved to 0.2.4. That fails at collection with `opentelemetry._events`, so I upgraded to 2.80.0 (see I-14). Node 24, `npm ci` OK, Playwright Chromium (headless shell) with fake-media flags, ffmpeg.
- **Docker not used.** Substitutions:
  - Postgres became SQLite+aiosqlite.
  - Redis became fakeredis `TcpFakeServer`.
  - The LLM became a pydantic-ai `FunctionModel`.
  - Groq/Sarvam became a local `fake_upstream.py` on :9100. Modes: ok/500/429/html/empty/nolang/noaudio/badb64/delay.
  - All keys are `test-key`.
- The real backend `main:app` was run through `run_backend.py` with only the providers mocked.
- Kokoro was not run with a real model (not installed). Only the code path, failure handling and trimming were unit tested.
- **Housekeeping:** the host env contained a real-looking Groq key. The harness forced `test-key`. A prior agent transcript, `/workspace/nawab-voice-qa-report/droid-run1.jsonl`, may contain it. Delete it and do not share it.

## 4. Test plan (Phase 2)

1. Existing suites (backend pytest, vitest, tsc, eslint).
2. REST voice: auth, validation, size/MIME, provider failure modes, rate limits, worker starvation, pagination caps, CORS, docs exposure.
3. WebSocket: auth (cookie/ticket/JWT-in-frame), voice prompt injection, malformed frames, limits, Redis-down fallback, queueing.
4. Config/units: env parsing, provider factories, Kokoro behaviour, `.env.sample` drift.
5. Next BFF via curl against a real dev server.
6. Frontend unit: hook, recorder, route handlers.
7. Real-browser E2E (happy, STT failure, TTS failure, interrupt, mic denied).
8. Diff review for non-voice regressions.

## 5. Test log

Files and logs:
- `tests/backend/test_rest_voice.py`: IDs B/S/Y/A/R.
- `test_ws.py`: W.
- `test_units_config.py`: K/F/U.
- `test_next_proxy_e2e.py`: N.
- `tests/frontend/*`: V/C/P.
- `e2e/voice_e2e.js`: E.

Results at a glance:
- Backend QA: **111 passed** (`logs/pytest-qa-backend.log`).
- Next proxy E2E: 14/14 passed.
- Frontend QA: **45 passed** (`logs/vitest-qa.log`).
- Playwright: 5 scenarios run.

"PASS" means the test passed. For tests that assert a defect, it means the defect was confirmed (the "Actual" column shows the defect).

| ID | Area | What / how | Expected | Actual | Result |
|---|---|---|---|---|---|
| EX1 | Existing backend | pytest default install | collect/pass | collection error `opentelemetry._events` (pydantic_ai 0.2.4) | FAIL (I-14) |
| EX2 | Existing backend | after pydantic-ai 2.80.0 | pass | 153 pass, 3 skip (numpy missing), 2 xfail | PASS w/ note |
| EX3 | Existing frontend | vitest | pass | 31 pass; heavy jsdom "play not implemented" noise | PASS |
| EX4 | Static | tsc --noEmit | 0 | 0 | PASS |
| EX5 | Static | eslint | clean | 5 errors, 2 warnings (set-state-in-effect: `page.tsx:46,61`, `NawabChat.tsx:637,649,671`) | FAIL (I-27) |
| B01 | REST | transcribe w/o auth | 401 | 401 | PASS |
| B04b | REST | non-numeric JWT `sub` | 401 | 401 | PASS |
| B09b | REST | `video/mp4` upload (Safari) | accept | 400 | FAIL (I-22) |
| B13 | REST | no part content-type, .wav/.mp3/.ogg | correct MIME | relabeled `audio/mp4` | FAIL (I-22) |
| B-size | REST | 8 MiB exact / over | pass / 413 | pass / 413 | PASS |
| B-empty/bad | REST | empty file, bad type, missing field | 4xx | 4xx | PASS |
| B17 | REST | provider 429 | 429/503 | 502 | FAIL (I-23) |
| S04 | REST | Sarvam >30s clip | rejected | not enforced in backend | FAIL (I-24) |
| S05 | REST | `STT_PROVIDER=azure` | error | silently Groq | FAIL (I-15) |
| S-ok | REST | Groq/Sarvam happy path, Urdu to hi retry | text | text | PASS |
| Y09 | REST | Sarvam TTS bad base64 | 5xx | 400 | FAIL (I-13) |
| Y-ok | REST | synthesize happy path / empty / 2001 chars | 200/422/422 | same | PASS |
| Y12 | REST | 10 slow TTS calls | health stays up | `/health` 503 (MAX_WORKERS semaphore starved) | FAIL (I-6) |
| Y13/Y14 | REST | CORS, docs only in dev | ok | ok | PASS |
| A07 | REST | list `limit>100` | clamp (docs) | 422 | FAIL (I-26) |
| A08 | Auth | OTP verify lockout | victim unaffected | attacker locks victim; valid OTP rejected | FAIL (I-5) |
| A09 | Auth | ws-ticket TTL | expires | expires | PASS |
| R01 | Rate limit | 20/min per IP, BAN_THRESHOLD=3 | per user | per IP: 429 then 403 ban | FAIL (I-4) |
| W01-W08 | WS | cookie/ticket/JWT-frame auth, single-use ticket, 10s auth timeout, voice prompt injected only when voice_mode and not persisted | as designed | as designed | PASS |
| W09 | WS | malformed JSON frame | error frame | `_receiver` dies, connection wedged | FAIL (I-1) |
| W10 | WS | non-object JSON | error frame | wedged | FAIL (I-1) |
| W11-W13 | WS | empty/overlong content, foreign thread | error | generic errors | PASS |
| W14 | WS | `voice_mode:"false"` | false | truthy | FAIL (I-8) |
| W15 | WS | cross-site Origin | rejected | accepted | FAIL (I-7) |
| W16 | WS | 2nd concurrent run | clear message | "Rate limit exceeded" | FAIL (I-18) |
| W17 | WS | 31st run | limited | limited | PASS |
| W18 | WS | slot freed on abrupt disconnect | freed | freed | PASS |
| W19 | WS | unhashable `thread_id` | clean error | connection closed/behaviour logged | PASS (note) |
| W20-W22 | WS | stray user_input, queue order, connect rate limit | as designed | as designed | PASS |
| W23/W24 | WS | Redis down | ticket 503, JWT frame works, voice REST ok | as expected | PASS |
| W25 | WS | JWT in auth frame with Redis | ok | ok | PASS |
| K01 | Config | blank `TTS_MAX_CHARS=`, `TTS_SPEED=`, `RATE_LIMIT=`, `API_TIMEOUT=`, `SESSION_TIMEOUT=` | default | startup ValueError | FAIL (I-9) |
| K03 | Config | `.env.sample` `COOKIE_SECURE=` in production | secure | False (SameSite=none, insecure) | FAIL (I-3) |
| K06 | Config | ENVIRONMENT default | consistent | settings 'production', sample 'development' | FAIL (I-25) |
| K07 | Config | sample vs Settings | in sync | 6 vars missing, 3 unused vars listed | FAIL (I-25) |
| K08 | Docs | VOICE.md | accurate | omits Sarvam; says "clamps" | FAIL (I-26) |
| F01 | Config | TTS factory aliases / unknown | alias ok / 503 | ok / 503 | PASS |
| U01 | Kokoro | silence trim | inter-chunk too | only outer edges | PASS (Minor, I-33) |
| U02 | Kokoro | 2000 chars with TTS_MAX_CHARS=500 | no truncation | silent truncation | FAIL (I-16) |
| U04 | Kokoro | load failure cached | cached | retried every request | FAIL (I-34) |
| U06 | Kokoro | load under concurrency | once | once | PASS |
| N01-N14 | Next BFF E2E | transcribe/synthesize/ws-token/me/chat-new/logout; limit=1000 to 422; threadId `..%2F` to 404 | works | 14/14 | PASS (N03 notes I-11; N13 I-31) |
| V01-V02, V04-V05 | Hook | state machine basics | ok | ok | PASS |
| V03 | Hook | sentence splitter | keeps "3.5", URLs | splits `["Price is 3.","5 rupees."]`, `["Visit www.","example."]` | FAIL (I-12) |
| V06 | Hook | markdown stripping | keep `_` | "Gomti_Nagar" to "GomtiNagar" | FAIL (I-12) |
| V07/V08 | Hook | TTS failure non-fatal, interrupt aborts | ok | ok | PASS |
| V09 | Hook | object URLs | balanced | 3/3 | PASS |
| V10 | Hook | auth failure reconnect | bounded | unbounded (11 sockets in 10 cycles) | FAIL (I-2) |
| V11 | Hook | error bubbles | one | one per cycle | FAIL (I-2) |
| V12 | Hook | reconnect mid-run | running reset | `running=true` forever | FAIL (I-2b) |
| V13 | Hook | run before auth | auth first | run sent before auth frame | FAIL (I-2c) |
| V14 | Hook | ticket fetch failure | user-visible error | silent | FAIL (I-10) |
| V15/V16 | Hook | send when not open, user_input | ok | ok | PASS |
| C01-C04 | Recorder | record/stop/transcribe/empty | ok | ok | PASS |
| C05 | Recorder | backend 502 | user message | silent idle | FAIL (I-10) |
| C06 | Recorder | permission denied | inline message | blocking `alert()` | FAIL (I-21) |
| C07/C08/C10-C12 | Recorder | cleanup, double click, Safari mp4 | ok | ok | PASS |
| C09 | Recorder | MediaRecorder ctor throws | stream stopped, right message | stream left open, "permission denied" | FAIL (I-11b) |
| C13 | Recorder | a11y | aria-label/pressed/live | none | FAIL (I-20) |
| P01-P02, P04-P09, P12-P13 | Routes | forwarding, cookies, errors | ok | ok | PASS |
| P03 | Routes | non-multipart transcribe | 4xx | 502 | FAIL (I-11) |
| P10 | Routes | synthesize timeout | timeout | none | FAIL (I-19) |
| P11 | Routes | body validation | validated | passthrough | PASS (note) |
| P14 | Routes | google login w/o Set-Cookie | error | 200, no cookie | FAIL (I-28) |
| P15 | Routes | cookie re-issue, no `access_token` in body | ok | ok | PASS |
| E1 | Browser | happy path | works | mic to listening (1 live track) to transcribe 200 to run `voice_mode:true` to 5 synthesize calls to audio plays; end: 0 tracks, AudioContext closed | PASS |
| E1b | Browser | object URLs | all revoked | 5 created, 4 revoked | FAIL (I-29) |
| E2 | Browser | STT 500 | message | 502, console only, idle | FAIL (I-10) |
| E3 | Browser | TTS 500 | notice | console only, text stays | FAIL (I-10, Medium) |
| E4 | Browser | interrupt during synthesis | can interrupt | mic `disabled=true` in thinking phase | FAIL (I-17) (partial: playback-phase click not completed) |
| E5 | Browser | mic denied | message | blocking alert, idle | PASS (I-21) |
| E6 | Browser | double WS and chat/new on load | single | 2 sockets, duplicate empty chats (dev StrictMode) | Suspected (I-30) |

## 6. Issues

Verification: **R** = Reproduced (executed), **C** = Code-reading, **S** = Suspected.

### High

**I-1 Malformed WS frame wedges the connection.**
- Location: `backend/src/api/ws.py:100-114` (`_receiver`). It only catches `WebSocketDisconnect`.
- Description: invalid or non-object JSON raises in the receiver task, which dies. `run_queue.get()` then waits forever and no error frame is sent.
- Repro: W09, W10.
- Verification: R.
- Fix: catch `JSONDecodeError`/`TypeError`/`ValueError`, send an error frame, `continue`. Validate that the frame is a dict. Wrap the loop in `try/finally` that cancels the processor.

**I-2 Frontend reconnects forever on auth failure.**
- Location: `frontend/app/hooks/useNawabWS.ts` ~620-639 (`ws.onopen` resets `reconnectAttemptsRef` before auth is verified; no close-code 4001 handling).
- Description: an expired session produces an endless socket and "Unauthorized" bubble loop (V10, V11).
- Verification: R.
- Fix: reset attempts only after the first server ack. Stop on an auth close code and redirect to login. Use backoff with a cap.
- **I-2b Reconnect mid-run leaves `running=true` forever.** The composer stays locked because the new socket never sends `run_done` (V12). Verification: R. Fix: reset `running` and voice phase on socket close.
- **I-2c `run` can be sent before the auth frame.** The ws-token fetch is async, but `sendMessage` only checks `readyState` (V13). The server rejects the run. Verification: R. Fix: gate on an `authed` flag or queue the run until authed.

**I-3 Insecure cookie default via `.env.sample`.**
- Location: `.env.sample` (`COOKIE_SECURE=` blank) with the settings parser.
- Description: blank resolves to False in production, with SameSite=none (K03).
- Verification: R at the settings level. The Set-Cookie header on an HTTP response was not exercised.
- Fix: treat blank as unset, default to `ENVIRONMENT==production`. Refuse SameSite=none without Secure.

**I-4 One shared per-IP rate limiter and ban for all users behind the Next BFF.**
- Location: the global RateLimiter keyed on `request.client.host`.
- Description: all browser traffic reaches the backend from the Next server's IP. One noisy user gets 429s, then a 403 IP ban for everyone (R01).
- Verification: R, using BAN_THRESHOLD=3 and RATE_LIMIT=20. In production the exact thresholds differ.
- Fix: key on the authenticated user id, and honour a trusted `X-Forwarded-For` from the BFF.

**I-5 OTP verify lockout DoS.**
- Location: `handlers/auth.py` OTP verify limiter (keyed on email only).
- Description: an attacker burns attempts for a victim's email, and the victim's valid OTP is then rejected (A08).
- Verification: R.
- Fix: key on email+IP and add a separate per-email OTP-guess counter that does not block valid-code verification from a different IP.

**I-6 Slow TTS starves the worker semaphore.**
- Description: 10 slow synthesize calls hold all `MAX_WORKERS=10` slots, so `/health` returns 503 and the whole API stalls (Y12).
- Verification: R.
- Fix: a separate limit for voice calls (for example 3), a per-user concurrency cap, health excluded from the semaphore, and a shorter upstream timeout.

**I-7 No Origin check on WebSocket accept.**
- Location: `ws.py:85` (`websocket.accept()`).
- Description: cross-site pages can open the socket (W15). Exploitability is limited because auth needs a ticket or a cookie, and the cookie is SameSite-limited. If `SameSite=none` is used (I-3), the risk goes up.
- Verification: R, for the missing check.
- Fix: validate `Origin` against `CORS_ORIGINS`.

### Medium

- **I-8 `voice_mode:"false"` is truthy.** `ws.py:125` uses `bool(...)` (W14). Verification: R. Fix: require `is True`.
- **I-9 Blank numeric env crashes startup.** `TTS_MAX_CHARS=`, `TTS_SPEED=`, `RATE_LIMIT=`, `API_TIMEOUT=` and `SESSION_TIMEOUT=` raise ValueError (K01). Only the `_env_int` ones tolerate blank. Verification: R. Fix: use one tolerant helper for all.
- **I-10 Silent voice failures.** An STT 502 only logs to the console and the UI returns to idle (C05, E2). A TTS failure leaves text only, with no notice (E3). `VoiceRecorderButton.tsx:167-171`. A ticket fetch failure is silent too (V14). A recording with no detected speech is dropped silently. Verification: R. Fix: add a toast or inline status, plus `aria-live`.
- **I-11 Transcribe proxy with a non-multipart body returns 502.** The `req.formData()` throw is caught by the generic catch (P03, N03). Fix: return 400/415.
- **I-11b MediaRecorder constructor throw leaves the mic stream open.** It also shows a misleading "permission denied" alert (C09). `VoiceRecorderButton.tsx:108-112, 219-223`. Verification: R (unit). Fix: wrap it in try/catch that stops the tracks. Pick a mime type with `isTypeSupported` over webm, mp4 and ogg.
- **I-12 TTS sentence splitter and cleaner are lossy.** It splits decimals, URLs and abbreviations ("3." / "5 rupees."). It also strips `_ # * \` ~`, so "Gomti_Nagar" becomes "GomtiNagar" (V03, V06). `useNawabWS.ts` `pullTtsUtterances` ~50-70. Verification: R. Fix: require whitespace plus an uppercase or Devanagari letter after the terminator, and `Intl.Segmenter`.
- **I-13 Bad base64 from the TTS provider returns 400.** `handlers/voice.py:48` maps `ValueError` to a client error (Y09). Fix: raise a dedicated provider exception to give 502.
- **I-15 Unknown `STT_PROVIDER` silently falls back to Groq.** `handlers/voice.py:20` (S05). TTS correctly returns 503. Fix: fail at startup or return 503.
- **I-16 TTS length mismatch.** The API accepts 2000 chars but Kokoro's `TTS_MAX_CHARS=500` truncates silently (U02). Fix: chunk, or reject with 413/422.
- **I-17 Mic disabled and not interruptible while synthesis is pending.** `buttonDisabled=(disabled||isThinking)&&!isRecording` at `VoiceRecorderButton.tsx:264`. The mic is disabled in the "thinking" phase (E4). The "Tap to interrupt" tooltip appears only while `isSpeaking`. Verification: R for the disabled state. I did not complete the click during actual playback. Fix: keep the button enabled while speech is pending or playing.
- **I-18 Misleading error on concurrent runs.** A second run by the same user (even on another connection) gets "Rate limit exceeded" (W16, WS_MAX_CONCURRENT_RUNS=1). Fix: a distinct "A run is already in progress" error.
- **I-19 No timeout on the synthesize and transcribe proxy fetch.** `maxDuration` is 300 and `app/lib/proxy.ts` has no AbortSignal (P10). The whole upload is also buffered in Next before the backend 8 MiB check. Fix: `AbortSignal.timeout` and a `content-length` pre-check.
- **I-14 Unpinned dependency breaks a fresh install.** `pydantic_ai` is unpinned and resolves to 0.2.4, which fails at test collection. `fastapi<0.166` is pinned. Fix: pin a tested pydantic-ai.
- **I-35 Existing test gaps.** Backend `numpy` is only in `requirements-tts`, so 3 tests skip. The existing hook test never really plays audio (jsdom noise). Providers are mocked everywhere and there are no WS malformed-frame tests.
- **I-36 Regression: `/api/v1/health/metrics` now requires auth.** Monitoring probes written against main will break. Verification: R. Fix: document it, or provide a separate token.
- **I-37 Regression: login JSON no longer contains `access_token`.** `build_user_payload` drops it. Non-cookie clients (mobile, scripts) lose the bearer flow. Verification: C. Fix: document it, or provide an opt-in.
- **I-38 `load_history` ignores the Redis snapshot when there is no session.** Extra DB hit once the session expires. Verification: C.

### Low

- **I-20 Accessibility.** The mic button has no `aria-label`/`aria-pressed` and there is no live status region (C13).
- **I-21 Blocking `alert()` for mic denial.** `VoiceRecorderButton.tsx:221`.
- **I-22 MIME allowlist and relabel.** The allowlist lacks `video/mp4`, `audio/x-m4a`, `audio/aac` and `audio/flac`. A part with no content-type is relabeled `audio/mp4` (`stt/upload.py:11-20, 70`). Safari/iOS may fail (B09b, B13).
- **I-23 Provider 429 becomes 502.** (B17) Pass the 429 through with `Retry-After`.
- **I-24 Sarvam 30s clip limit is not enforced on the backend.** Only the frontend 29s timer applies (S04).
- **I-25 `.env.sample` drift.** `SARVAM_STT_URL`, `SARVAM_TTS_URL`, `SARVAM_TTS_SPEECH_SAMPLE_RATE`, `MAX_USER_MESSAGE_CHARS`, `MAX_HISTORY_CHARS` and `HUGGINGFACE_HUB_TOKEN` are missing. `OPENAI_API_KEY`, `OPENAI_BASE_URL` and `LOGFIRE_TOKEN` are listed but not read. The ENVIRONMENT default differs (K06, K07).
- **I-26 Doc/behaviour mismatch.** `docs/VOICE.md` omits the Sarvam providers and says "clamps" while limit>cap returns 422 (A07, K08). The `limit` cap is also evaluated at import time.
- **I-27 ESLint errors.** `react-hooks/set-state-in-effect` at `page.tsx:46,61` (file not in the diff, so likely pre-existing). `NawabChat.tsx:637,649,671` is in a changed file and I did not compare it with main. Verification: R (lint run).
- **I-28 Google login route returns 200 without a cookie when the upstream Set-Cookie is missing.** It re-parses Set-Cookie with a regex. `lax` and `secure: IS_PROD` are hard-coded, and Max-Age is 24h in google vs 7d in verify-otp (P14).
- **I-29 One object URL left unrevoked** after the last chunk (E1b, 5 created vs 4 revoked).
- **I-31 Pre-existing: the `threadId` is interpolated unescaped** into the conversation proxy URLs (N13). It returned 404 in my test, so it is not exploitable there. Also, the sidebar sends `page=N` while the backend supports `limit`/`offset` only (N-page), so pagination does not advance.

### Minor

- **I-30 Dev-mode double WS and duplicate `chat/new`** (Suspected, StrictMode).
- **I-32 The 29s watchdog `setTimeout` is never cleared** (`VoiceRecorderButton.tsx:176-178`). The VAD uses a fixed threshold of 15.
- **I-33 Kokoro trims silence only at the outer edges** (U01).
- **I-34 A failed Kokoro load is retried on every request** (U04).
- **I-39 Sarvam httpx clients are never closed.** The async client is module-level and the sync `httpx.Client` carries the API key in its default headers. A provider error logs the full response body.
- **I-40 Hallucination filter and `stt/__init__`.** The filter only covers "thanks for watching" variants (C04). `stt/__init__.py` exports only the Groq `transcribe_audio`. `.gitignore` adds dev-machine-specific `.venv-tts312/.venv-py314`.

(I-1 to I-7 are High, which is 7 including I-2 with its sub-issues. Counts in section 1 treat I-2b/I-2c as part of I-2.)

## 7. Regressions vs main

- I-36: `/health/metrics` needs auth.
- I-37: `access_token` was removed from the login body.
- I-38: `load_history` extra DB hit.
- Error envelope change from `{error:...}` to the shared envelope in the BFF routes. I grepped the frontend and found no consumer of `.error`.
- `delete_conversation` now returns a generic 404.
- The list `limit` cap now returns 422, where main had no cap.
- `agent/prompt.py` rule 1 was changed ("speak first, then show" removed), which changes non-voice persona behaviour. Verification: C, not behaviour-tested.
- Cookie-only auth for browsers (the BFF re-issues `lax`). Staging over plain http will break (`secure: IS_PROD`).

## 8. Modularity and dead code

- The STT/TTS provider factories are clean and aliased. `src/stt/__init__.py` exports only the Groq function (dead or misleading).
- Voice sentence splitting, cleaning and playback are all in the 700+ line `useNawabWS.ts`. Extracting `useVoicePlayback` and `lib/tts.ts` would make it testable.
- `NawabChat.tsx` mixes voice phase logic with the layout.
- Duplicate cookie parsing in the auth routes.

## 9. Not tested and manual checklist

Not tested:
- Real Groq/Sarvam/Kokoro audio quality or latency.
- Real Postgres and Redis (SQLite and fakeredis used).
- B21 (30s upstream timeout), deselected.
- Safari/iOS/Firefox, real microphones, and Bluetooth devices.
- Autoplay policy on a real mobile browser. Unlock uses a silent WAV.
- Prod build (`next build`), HTTPS cookies, and the real Set-Cookie header with `COOKIE_SECURE` blank.
- LLM voice-style quality, since the LLM was a fake. The real prompt effect was not evaluated.
- Playback-phase interrupt (I-17).
- Load and soak tests.

Manual checklist:
1. On iOS Safari, record, transcribe and play a reply.
2. Deny the mic permission and confirm the message.
3. Log in over HTTPS and inspect the cookie flags.
4. Expire the session during a run and watch the reconnects.
5. Run a long reply and tap the mic to interrupt, with real audio.
6. Check Urdu and Hindi input.
7. Run two users behind one proxy and trigger rate limiting.

## 10. Artifact index (`/workspace/nawab-voice-qa-report/`)

- `tests/backend/`: `fake_upstream.py`, `fake_upstream_run.py`, `run_backend.py`, `util.py`, `conftest.py`, `test_rest_voice.py`, `test_ws.py`, `test_units_config.py`, `test_next_proxy_e2e.py`. The last one needs the Next dev server on :9001 and a backend on :9310.
- `tests/frontend/`: `qa.hook.test.tsx`, `qa.recorder.test.tsx`, `qa.routes.test.ts`, `run_frontend_qa.sh`.
- `e2e/`: `voice_e2e.js`, `shot.js`.
- `logs/`:
  - `pytest-existing.log`, `pytest-qa-backend.log`
  - `vitest-existing.log`, `vitest-qa.log`
  - `tsc.log`, `eslint.log`
  - `backend-*.log`, `fake-upstream*.log`, `next-dev-e2e.log`
  - `e2e-*.json`, `e2e-*.png`
- `droid-*.{md,jsonl,err}`: harness files. Delete `droid-run1.jsonl` (see section 3).

---

## 11. Verification (independent spot-check by the reviewing agent)

Method: I read the cited code on `priyanshu/voice-feature` (commit `7e92c19`) and compared it with `origin/main`. I re-ran the config checks myself. I also checked droid's test bodies and logs (`logs/pytest-qa-backend.log`: 111 passed; `logs/vitest-qa.log`: 45 passed; `logs/e2e-*.json` Playwright traces). Status meanings:
- **Confirmed**: I verified it in the code, and droid's test or log reproduces it.
- **Confirmed (code)**: I verified it in the code, but it was not reproduced at runtime.
- **Droid-only**: plausible, but I did not independently verify it.
- **False positive**: wrong.

Nothing was pushed or changed on GitHub. The push URL is still disabled.

| ID | Droid severity | My status | Notes / severity adjustment |
|---|---|---|---|
| I-1 malformed WS frame wedges connection | High | **Confirmed** | `ws.py:100-113`: `_receiver` only catches `WebSocketDisconnect`. `receive_json()` on bad JSON, or `data.get` on a non-dict, raises. The task dies and never puts `None`, so `run_queue.get()` (line 119) waits forever and the socket stays open. W09/W10 assert exactly this. **Pre-existing on main**: main has the same receiver loop. |
| I-2 endless reconnect on auth failure | High | **Confirmed** | `useNawabWS.ts:636` resets `reconnectAttemptsRef = 0` in `onopen`, before auth. If the ticket is missing, the server closes with 4001 after 10 s, and `onclose` always sees attempt 0 < 3, so it loops forever. V10 reproduces it. |
| I-2b reconnect mid-run leaves `running=true` | High | **Confirmed** | `onclose` (`:650-671`) never resets `running` while reconnecting. The new socket gets no `run_done`, so the composer stays disabled (`NawabChat.tsx:787`). V12. |
| I-2c `run` sent before auth frame | High | **Confirmed** | `onopen` awaits `/api/ws-token` before sending `auth` (`:620-635`). `sendMessage` (`:729`) only checks `readyState === OPEN`. A run sent during that window reaches the server first, which treats it as the auth frame and closes with 4001 (W08). V13. |
| I-3 blank `COOKIE_SECURE=` in `.env.sample` | High | **Confirmed, suggest Medium** | I re-ran it: with `ENVIRONMENT=production` and `COOKIE_SECURE=` blank, `COOKIE_SECURE` is False (SameSite=none). Unset gives True. `settings.py:129-133` treats blank as an override. Browser logins go through the Next BFF, which re-issues its own cookie (`secure: IS_PROD`, `lax`), so the impact is limited to clients that use the backend cookie directly, for example the WS cookie path or non-browser clients. |
| I-4 shared per-IP rate limit/ban behind the BFF | High | **Confirmed (mechanism)** | `rate_limiter.py:84` keys on `request.client.host`. All proxied REST calls (transcribe, synthesize, chat/new, auth) arrive from the Next server's address. Production impact depends on `RATE_LIMIT` (default 100/min) and `BAN_THRESHOLD`. Droid tested with 20 and 3. Pre-existing design, but voice adds 2+ REST calls per turn. |
| I-5 OTP verify lockout DoS | High | **Confirmed, suggest Medium** | `handlers/auth.py:267-268` checks `check_otp_verify_rate_limit(email)` before the OTP. `redis.py:195` keys it on email only. An attacker can burn 5 attempts and the victim's valid OTP is rejected for up to 600 s. The damage is temporary and needs repeating. |
| I-6 slow TTS starves `MAX_WORKERS` semaphore | High | **Confirmed** | `main.py` `throttle_and_time_request` holds `acquire_worker()` for the whole request, including `/health`, and TTS can take up to the 30 s upstream timeout. Y12: 10 slow syntheses make `/health` return 503. The semaphore itself is pre-existing; voice adds long-running requests. |
| I-7 no Origin check on WS | High | **Confirmed missing check, suggest Low/Medium** | `ws.py:85` calls `accept()` unconditionally. Auth still needs a ticket or cookie, and the browser WS uses ticket auth, so there is no clear exploit. Defence-in-depth only. |
| I-8 `voice_mode:"false"` truthy | Medium | **Confirmed, suggest Low** | `ws.py:125` uses `bool(...)`. The real frontend always sends a boolean. |
| I-9 blank numeric env crashes startup | Medium | **Confirmed** | I re-ran it: blank `RATE_LIMIT`, `TTS_SPEED`, `SESSION_TIMEOUT` and `API_TIMEOUT` each raise ValueError. Blank `MAX_STT_FILE_BYTES` falls back to the default through `_env_int`. Also true for blank `SARVAM_TTS_PACE` (`settings.py:48`). |
| I-10 silent voice failures | Medium | **Confirmed** | `VoiceRecorderButton.tsx:167-171` only does `console.error` and goes idle. E2 (STT 502) and E3 (TTS 500) show no user-facing message in the page text. |
| I-11 non-multipart transcribe via proxy gives 502 | Medium | **Confirmed (droid test), suggest Low** | The `req.formData()` error falls into the generic catch (`transcribe/route.ts`). P03/N03. |
| I-11b MediaRecorder ctor throw leaks mic, misleading alert | Medium | **Confirmed** | `streamRef.current = stream` is set at line 105. `new MediaRecorder(...)` at line 112 can throw, and the catch at 219-223 does not stop the tracks. C09 and the E5 log (`NotSupportedError` followed by the alert "Microphone permission denied or not found."). |
| I-12 sentence splitter/cleaner lossy | Medium | **Confirmed** | `useNawabWS.ts:54` splits on every `.?!।` with no check for a following space or digit. The cleaner at `:333` strips `[*#_`~]`. The E2E happy log shows 5 synthesize calls for "नमस्ते। मैं नवाब हूँ। [VOICE_ON] Price is 3.5 rupees. Done?", which fits the decimal split. |
| I-13 bad base64 from Sarvam TTS gives 400 | Medium | **Confirmed, suggest Low** | `sarvam.py:55` `base64.b64decode` raises `binascii.Error`, a `ValueError` subclass, and `handlers/voice.py:47` maps `ValueError` to 400. Y09. |
| I-14 unpinned `pydantic_ai` | Medium | **Confirmed, pre-existing** | `requirements.txt:11` has `pydantic_ai` with no version, and `backend-install.log` shows 0.2.4 installed. The same line is on main. |
| I-15 unknown `STT_PROVIDER` falls back to Groq | Medium | **Confirmed, suggest Low** | `handlers/voice.py:19`: anything that isn't `sarvam` goes to Groq. S05. |
| I-16 API allows 2000 chars, Kokoro truncates at 500 | Medium | **Confirmed** | `handlers/voice.py:13` sets `max_length=2000`. `kokoro.py:100` clips to `TTS_MAX_CHARS` (500). Only applies to Kokoro; Sarvam forwards the full text (Y05). It matters only if a reply exceeds 500 chars, while the voice prompt asks for 2–3 sentences. |
| I-17 mic disabled while thinking / synthesis pending | Medium | **Confirmed (partially)** | `NawabChat.tsx:184` and `:216-219` disable the mic when `voicePhase === "thinking"`. "thinking" includes transcribing, the voice turn and `speechPending`. E4 recorded `title "Nawab is thinking…" disabled=true`. Interrupting during actual playback (phase "speaking") was not tested. |
| I-18 concurrent run says "Rate limit exceeded" | Medium | **Confirmed, suggest Low** | `ws.py:148-150`. |
| I-19 no timeout on proxy fetch | Medium | **Confirmed (code)** | Neither voice proxy route passes a signal to `fetch`. The synthesize route sets `maxDuration = 300`. |
| I-35 test gaps | Medium | Low (observation) | Valid observation, not a product bug. |
| I-36 `/health/metrics` now needs auth | Medium | **Confirmed (intentional)** | The diff adds `Depends(get_current_user_id)` with the comment "avoid public reconnaissance". It is a breaking change for monitors only if they scrape metrics. Suggest Low. |
| I-37 login JSON drops `access_token` | Medium | **Confirmed (intentional hardening)** | `handlers/auth.py:130-140`. Suggest Low, unless non-browser clients rely on it. |
| I-38 `load_history` skips Redis snapshot without session | Medium | **Confirmed (code), suggest Low** | `chat.py:126-131`: performance only, because it falls back to the DB. |

Low/minor spot-checks:
- **I-20** Confirmed: the button has only `title` and `aria-busy`, no `aria-label` or `aria-pressed`.
- **I-21** Confirmed: `alert()` at `VoiceRecorderButton.tsx:221`.
- **I-22** Confirmed: the allowlist lacks `video/mp4` and `audio/x-m4a` (`upload.py:11-20`), and line 70 relabels to `audio/mp4`.
- **I-25** Partly confirmed: the Sarvam URL vars are missing from `.env.sample`. The claim that `OPENAI_API_KEY` is "unused" is weak, because the sample comment says pydantic-ai reads it from the environment.
- **I-26** Confirmed: `docs/VOICE.md:26` says "clamps", while `api/chat.py:26` uses `le=settings.MAX_LIST_LIMIT`, which returns 422.
- **I-28** Confirmed: `google/route.ts` returns 200 when no token is found in Set-Cookie. The 24 h vs 7 d default difference is real.
- **I-29** Confirmed: `playNextReadyChunk` revokes the previous URL only when the next chunk starts, so the last URL stays until the next turn. E1b: 5 created, 4 revoked.
- **I-30** Confirmed in dev: every E2E log shows two `POST /api/v1/chat/new` calls on load and duplicate WS opens. This is StrictMode behaviour in `next dev`. Not checked in a production build.
- **I-31** Confirmed, pre-existing: the `threadId` is interpolated raw (Next decodes params, so `../` is possible), and the sidebar sends `page=` while the backend reads `offset`.
- **I-32** Confirmed: the `setTimeout` at `:176-178` is not cleared. It is guarded by the recording id, so it is harmless.
- **I-40** Confirmed: `stt/__init__.py` exports only Groq, and `.gitignore` adds `.venv-tts312` and `.venv-py314`.
- **I-23, I-24, I-27, I-33, I-34, I-39**: Droid-only. I did not check these individually.

Additional observation (mine): in `VoiceRecorderButton.tsx:108-110` the mime choice falls back to `"audio/mp4"` without calling `isTypeSupported`. Browsers that support neither webm nor mp4 recording hit I-11b.

Housekeeping: a real-looking `GROQ_API_KEY` from the box environment appeared in `droid-run1.jsonl` and one droid script log. I redacted both in place as `[REDACTED_GROQ_KEY]`. The key also appears in git-ignored `frontend/.next` dev cache files. It is not in any committed file.

### Revised severity after verification
- Critical: 0.
- High: I-1 (pre-existing), I-2/I-2b/I-2c, I-4, I-6.
- Medium: I-3, I-5, I-10, I-11b, I-12, I-16, I-17, I-19.
- Low/Minor: everything else, including the downgraded I-7, I-8, I-11, I-13, I-15, I-18, I-36 and I-37.
- False positives: none outright. I-25 is partly overstated.
