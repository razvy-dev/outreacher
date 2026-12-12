# 2026-12-12 — T05: Audio-to-text (MP3 → text) adapter

- **Contributor**: `alex`
- **Task ID**: `T05` (STT provider adapter; feeds `T30`/`T31` transcripts)

## What changed and why

`backend/app/infrastructure/ai/audio_to_text/`, mirroring `text_to_audio`:

- `types.py` — `TranscriptionConfig` (model, language, temperature, `timestamps`, max_bytes=25MB, timeout, retries), `TranscriptionResult` (`text`, `segments`, `words`, `language`, `duration_s`, `error`), plus `TranscriptSegment`/`TranscriptWord`.
- `base.py` — Protocol + `BaseAudioToTextClient` (validation, timeout, retry/backoff, never raises).
- `providers/elevenlabs.py` — `POST /v1/speech-to-text` (multipart, `scribe_v2`), `timestamps_granularity=word|none`; words → sentence segments (split on `.!?…`); `duration_s` = end of last word; `language` is the code returned by ElevenLabs (e.g. `ron`).
- `factory.py` — `build_client("elevenlabs", api_key)`.
- Config: `ELEVENLABS_STT_MODEL` (default `scribe_v2`); same `ELEVENLABS_API_KEY`.
- Replaced the earlier OpenAI implementation (decision: ElevenLabs).

## Architectural decisions raised to Razvan

- STT contract with word + sentence timecodes (T30). **Status**: pending review.

## Checks

- `ruff`, `mypy`, `ty` pass. Mock-transport smoke test: words/segments/duration/language parsed correctly.
- Live ElevenLabs call: not yet run (`backend/scripts/audio_roundtrip.py`).

## Limitations

- 25 MB cap (client-side); no chunking; diarization and audio-event tagging disabled; model name `scribe_v2` unverified against the live API.
