# 2026-12-12 — T05: Text-to-audio (TTS → MP3) adapter

- **Contributor**: `alex`
- **Task ID**: `T05` (TTS provider adapter; feeds `T32` licensed voiceover)

## What changed and why

`backend/app/infrastructure/ai/text_to_audio/`, structured like `ai/messages`:

- `types.py` — `SpeechConfig` (model, voice_id, language_code, stability, similarity_boost, style, speed 0.7–1.2, max_chars=5000, timeout, retries), `SpeechResult` (`audio` mp3 bytes, `characters`, `error`, `.ok`).
- `base.py` — `TextToAudioClient` Protocol + `BaseTextToAudioClient` (validation, timeout, retry/backoff, never raises from `synthesize()`).
- `providers/elevenlabs.py` — `POST /v1/text-to-speech/{voice_id}?output_format=mp3_44100_128` via `httpx`.
- `factory.py` — `build_client("elevenlabs", api_key)`.
- Shared `backend/app/infrastructure/ai/elevenlabs.py` — HTTP client builder + error mapping (401/403 auth, 429 rate limit, quota_exceeded, 5xx transport); never echoes response bodies. Error classes reused from `ai/messages/errors.py`.
- `core/config.py`: `ELEVENLABS_API_KEY` (SecretStr, optional), `ELEVENLABS_TTS_MODEL` (default `eleven_multilingual_v2`), `ELEVENLABS_VOICE_ID` (default premade George — choose a Romanian-capable voice).
- Switched from OpenAI to ElevenLabs on Alex's decision (naturalness). OpenAI adapter removed; no new dependency (`httpx` already present).

## Update: voice per language

- `text_to_audio/voices.py`: `speech_config_for_language(language, model=, voices=, default_voice=)` normalizes the code (`ro-RO` → `ro`), picks the mapped voice and sets `language_code`; unmapped languages fall back to `ELEVENLABS_VOICE_ID`.
- Config: `ELEVENLABS_VOICES` (JSON env, e.g. `{"ro":"<voice_id>","en":"<voice_id>"}`). Must also be set in Railway.
- `audio_roundtrip.py` picks the voice from `--language`.

## Update: automatic voice per language

- `SpeechConfig.voice` is now optional; with `language_code` (+ optional `gender`) the voice is chosen automatically (`providers/elevenlabs_voices.py`, `VoiceResolver`): (1) account voices whose `verified_languages`/labels include the language, best category first; (2) else the most-used `professional` Voice Library voice, **added to the ElevenLabs account via API** (uses a custom-voice slot); (3) else `fallback_voice` (`build_client(..., fallback_voice=settings.ELEVENLABS_VOICE_ID)`). Choice cached per (language, gender) in memory. Explicit `voice` always wins.
- Architectural note: step (2) mutates the ElevenLabs account (voice slots); needs Razvan's OK and voice licence check (commercial use).
- Check: mock-transport test covers account match, library add + caching, fallback, validator. Live behaviour (response shapes of /v2/voices, /v1/shared-voices, /v1/voices/add) not yet verified.

## Files touched

`ai/text_to_audio/*`, `ai/audio_to_text/*`, `ai/elevenlabs.py`, `core/config.py`, `backend/scripts/audio_roundtrip.py`, this journal.

## Architectural decisions raised to Razvan

- New TTS provider contract + shared ElevenLabs HTTP helper; reuse of `ai/messages` error types. **Status**: pending review.
- Provider is ElevenLabs only (Alex's decision). Licensing/rights (OQ-07): voice must be a licensed/generic voice, no unauthorized cloning; AI-voice disclosure to end users may be required.

## Checks

- `ruff`, `mypy`, `ty` pass. Smoke test with `httpx.MockTransport`: request URL/body correct, mp3 bytes returned, 401 mapped to `auth` without leaking body.
- Live ElevenLabs call: **not yet run** (run `uv run python -m scripts.audio_roundtrip` from `backend/`).

## Limitations

- Credit-based plan; no chunking above 5000 chars; no duration measurement; `eleven_v3` untested.
- `ELEVENLABS_API_KEY` must also be set in Railway for services that use it.
