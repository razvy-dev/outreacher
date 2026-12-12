# N19 voiceover: ElevenLabs primary + OpenAI TTS fallback, ducked mix

Contributor: razvan. Task: N19/N20/N21 voiceover quality (media_render).

## What changed
- New `ai/text_to_audio/providers/openai.py` (`OpenAITextToAudioClient`, gpt-4o-mini-tts, MP3, SDK retries 0, per-call timeout, errors mapped via the OpenAI `map_error`: auth/rate_limit/transport/bad_response). Style `instructions` = natural, energetic ad read in the target language (name from a language map). Voice: `config.voice`, else `ash` for gender=male, else `coral`. Registered `"openai"` in `factory.py`.
- Config: `TTS_PROVIDER` (default elevenlabs), `TTS_FALLBACK_PROVIDER` (default None), `OPENAI_TTS_MODEL=gpt-4o-mini-tts`, `OPENAI_TTS_VOICE=coral`. `backend/.env`: `TTS_PROVIDER=elevenlabs`, `TTS_FALLBACK_PROVIDER=openai`.
- N19 (`voiceover_node.py`): tries primary then fallback; per provider key/model/voice; rights gate = generic stock voice only (OpenAI voice must be in the stock list; ElevenLabs uses the configured library voices; never a clone). Payload persists provider, model, voice_id, language, `fallback_used`, `attempts` (error kinds), `voiceover_duration_ms`, `ai_generated_voice=true` + `ai_voice_disclosure`. Script: N18/N14 `voiceover_text`, then Short draft.
- Compiler: `decide_scene_audio` with a voiceover => default `mix` (voiceover over ducked source) for keep/mix_approved, `voiceover` only for replace_voiceover, mute+voiceover => voiceover only. Mix = source * 0.5 then sidechaincompress keyed by the narration (ratio 10, attack 15 ms, release 400 ms, measured ~0.05-0.22x of original under speech), alimiter. New `fit_voiceover` + `_fit_voiceover` step: loudnorm, atempo <=1.15x if longer, pad with silence, trim to exact output length (WAV, so per-scene slices at output_start_ms stay in sync); `voiceover_too_long` compile error if it still would not fit.
- N20 (`align_node.py`): uses N19 duration; mode `mix_approved`/`replace_voiceover`, labelled, includes tempo, ducking, provider/voice, AI disclosure. If narration cannot fit even at 1.15x it adds issue `voiceover_too_long` (warning) and falls back to source audio (never cut mid-word).
- `render_service.voiceover_asset_id`: no longer falls back to N19 when N20 has a plan (so the too-long fallback holds).
- `scripts/smoke_media_render.py`: `--voiceover-text` (default Bulgarian ad line, fed as N14 voiceover_text); N19 voiceover asset is now cleaned up too.

## Checks
- ruff check/format, mypy on touched files: clean.
- Live OpenAI TTS: bg and en returned MP3; bad key -> kind=auth.
- Smoke `--live` (Reel 06): ElevenLabs primary -> N20 mix_approved, N21 19000 ms, drift 0 ms, N22 passed. Forced bad ElevenLabs key -> fallback openai/coral, N22 passed. Over-long text -> `voiceover_too_long` issue + source audio. Slightly long text -> sped up 1.129x, N22 passed. Output: ffprobe h264 1080x1920 19.0 s + aac 48k stereo 19.0 s. Copy at `output/pipeline/smoke-render-voiceover.mp4`.
- All Asset rows and S3 objects created by the smokes were deleted by the script.

## Limits / follow-ups
- Narration is not word-aligned; captions follow EDL scene intervals.
- Voice is one per provider (no per-language OpenAI mapping); ElevenLabs keeps `ELEVENLABS_VOICES`.
- Ducking amount is deterministic from fixed constants, tuned on pink noise, not by ear on every source.
- Running containers need a recreate to pick up the new `.env` keys.
