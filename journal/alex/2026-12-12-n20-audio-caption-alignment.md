# 2026-12-12 — N20 audio and caption alignment

- Contributor: alex.
- Task: Campaign video quality roadmap N20, `align_audio_and_captions.py`.
- Added contracts and an isolated aligner adapter to turn timestamped words into bounded caption cues mapped to output scenes. Checks reading speed, caption length, overlap/timestamp validity, output bounds, and the explicit mute/replace requirement when intelligible source speech cannot be separated.
- Files touched: `backend/app/infrastructure/workflows/campaign_generation/nodes/align_audio_and_captions.py`; this journal entry.
- Architectural decisions: no graph integration, persistence changes, or provider selection. Forced alignment is an injected service.
- Checks: no automated tests run or added. Python syntax compilation and `git diff --check` passed.
- Limitations/follow-up: caption line wrapping/visual measurement belongs in render preflight/QA. Timing quality depends on the injected alignment service; durations are not guessed when alignment is unavailable.
