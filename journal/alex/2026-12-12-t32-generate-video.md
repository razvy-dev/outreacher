# 2026-12-12 — T32/T04 (spike): FFmpeg media probing & video+audio renderer

- **Contributor**: `alex`
- **Task ID**: `T32` (Delivery order #1 — FFmpeg renderer spike) & `T04` handoff (media probing via `ffprobe`)

## What changed and why

Implemented `backend/app/infrastructure/generate_video/` to probe input media files and render an MP4 output combining an input video file and an input audio file using `ffprobe` and `ffmpeg`:

- `types.py`:
  - `VideoGenerationError(AppError)` for structured error reporting (`media_not_found`, `ffprobe_not_found`, `ffprobe_timeout`, `invalid_media`, `missing_video_stream`, `missing_audio_stream`, `ffmpeg_not_found`, `ffmpeg_timeout`, `ffmpeg_render_failed`, `invalid_rendered_output`, `empty_video_input`, `empty_audio_input`).
  - `MediaProbe`, `VideoStreamInfo`, `AudioStreamInfo` (parsed from `ffprobe -of json`).
  - `RenderConfig` (`audio_mode`: `"replace" | "mix"`, `duration_policy`: `"match_video" | "match_audio" | "shortest"`, `source_audio_volume`, `voiceover_volume`, codec/preset/CRF/pixel format/faststart/timeout).
  - `RenderResult` (`output_path`, `probe`, `audio_mode`, `duration_policy`, `elapsed_ms`).
- `probe.py`:
  - `probe_media(path, *, timeout_s=30.0)` runs `ffprobe` asynchronously with `asyncio.create_subprocess_exec` (argument list, no shell) and timeout cleanup.
- `renderer.py`:
  - `generate_video(video_path, audio_path, output_path, *, config=None)` probes both inputs, validates video/audio streams, renders into a per-job `tempfile.TemporaryDirectory`, re-probes the rendered output MP4, and atomically moves it to `output_path`.
  - `generate_video_bytes(video_bytes, audio_bytes, *, video_ext=".mp4", audio_ext=".mp3", config=None)` convenience wrapper for in-memory bytes (e.g. S3 `download_bytes` + ElevenLabs `SpeechResult.audio`).
- `__init__.py`: exports public types and functions.

## Files touched

- `backend/app/infrastructure/generate_video/__init__.py` (new)
- `backend/app/infrastructure/generate_video/types.py` (new)
- `backend/app/infrastructure/generate_video/probe.py` (new)
- `backend/app/infrastructure/generate_video/renderer.py` (new)
- `journal/alex/2026-12-12-t32-generate-video.md` (new)

## Architectural decisions raised to Razvan

- Placed the FFmpeg/FFprobe adapter under `backend/app/infrastructure/generate_video/` as a pure technical infrastructure module (mirroring `infrastructure/storage/` and `infrastructure/ai/`), decoupled from DB models and Taskiq tasks until `T01`/`T03`/`T31` contracts are finalized.
- Default `audio_mode="replace"` replaces the source audio track rather than mixing, matching the `docs/spec/technical-spec.md` §8.2 rule against silently leaving source-language speech under translated narration (`audio_mode="mix"` is opt-in).

## Checks run and results

- `cd backend && uv run mypy app/infrastructure/generate_video` — **passed** (0 issues across 4 files).
- `cd backend && uv run ty check app/infrastructure/generate_video` — **passed**.
- `cd backend && uv run ruff check app/infrastructure/generate_video` — **passed**.
- `cd backend && uv run ruff format --check app/infrastructure/generate_video` — **passed**.
- Live `ffmpeg` 8.0 / `ffprobe` smoke test with synthetic 2s MP4 + 1s MP3:
  - `generate_video` (`replace` + `match_video`): **passed** (`duration_ms=2000`, video + audio streams verified).
  - `generate_video` (`mix` + `match_audio`): **passed** (`duration_ms=1000`, video + audio streams verified).
  - `generate_video_bytes`: **passed** (22,990 bytes returned, video + audio streams verified).

## Known limitations, follow-up work, and handoffs

- Currently handles single video + single audio input (no SRT/ASS captions, multi-scene trim/reorder, or end-card composition yet — those will layer onto `_build_ffmpeg_command` when `T31` edit-plan contracts land).
- **Handoff to Sebi (`T04`)**: `probe_media()` can be reused directly for uploaded asset validation/probing.
