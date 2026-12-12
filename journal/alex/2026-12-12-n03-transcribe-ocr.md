# 2026-12-12 — N03 transcription and OCR

- Contributor: alex.
- Task: Campaign video quality roadmap N03, `transcribe_and_ocr.py`.
- Added isolated typed transcript and OCR contracts. Audio is extracted with FFmpeg and sent to the existing STT adapter; OCR is injected and receives representative-frame records from an injected frame extractor. Results carry timestamps, normalized text boxes, language and explicit warnings; the source remains untouched.
- Files touched: `backend/app/infrastructure/workflows/campaign_generation/nodes/transcribe_and_ocr.py`; this journal entry.
- Architectural decisions: no graph integration, persistence changes, or new OCR provider. Frame decoding/OCR stay behind injected service ports.
- Checks: no automated tests run or added. Python syntax compilation and `git diff --check` passed.
- Limitations/follow-up: current STT result contract has no confidence values, so low-confidence transcript detection can only work when a later adapter supplies them. The current frame extractor contract needs a concrete bounded sampler. N03 output must be persisted as a new artifact by the future shared node runtime; corrections must create a new artifact version.
