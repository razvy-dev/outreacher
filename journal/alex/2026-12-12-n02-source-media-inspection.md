# 2026-12-12 — N02 source media inspection

- Contributor: alex.
- Task: Campaign video quality roadmap N02, `inspect_source_media.py`.
- Added an isolated media inspection node adapter using the existing `ffprobe` utility plus FFmpeg scene-change detection. It validates video stream and duration, reports media metadata, bounded timecoded scene candidates, representative timestamps and missing-audio warnings. It does not modify source media or connect to `graph.py`.
- Files touched: `backend/app/infrastructure/workflows/campaign_generation/nodes/inspect_source_media.py`; this journal entry.
- Architectural decisions: no schema/migration or graph integration. Scene boundary scores are explicitly uncalibrated placeholders because FFmpeg's scene filter does not return a probability. Persistence and asset resolution remain with the future shared node runtime.
- Checks: no automated tests run or added. `git diff --check` and Python syntax compilation performed.
- Limitations/follow-up: frame pixels are not extracted; the result provides representative timestamps for a bounded downstream sampler. `ffmpeg`/`ffprobe` must be installed. Integrate with shared node artifact/context contracts after the common runtime is finalized.
