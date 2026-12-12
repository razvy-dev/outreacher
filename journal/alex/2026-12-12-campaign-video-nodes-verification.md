# 2026-12-12 — Campaign video node verification pass

- Contributor: alex.
- Task: Verification pass for roadmap nodes N02–N04, N14–N15, N17–N21, N23–N24.
- Checks: Ruff check/format, mypy, ty, Python 3.14 syntax compilation, and `git diff --check` passed for the workflow node package. Manual async smoke probes passed for N02 using a generated 2-second FFmpeg fixture; N03 with stub STT/OCR/frame sampler; N14/N15/N17/N20 with stub provider ports; N18 with one revision; N19 with stub TTS/writer and the negative rights gate; N21 orchestration with a fake compiler and asset writer; N23 advisory no-issues path; N24 rerender success and rerender-limit blocking paths.
- Fixes during verification: replaced runtime introspection of a `Literal` alias in N17 with an explicit dimension set; tightened action/frame-extractor types in N03/N20; N24 reports `rerendered` after the rerender completes; N21 rejects rendered duration mismatch.
- Limitations: provider, OCR, asset storage, semantic model and FFmpeg plan compiler adapters were stubbed. N21 did not produce or decode a real rendered MP4. No live S3, ElevenLabs, OCR or human review flows were exercised. Tests are manual smoke scripts, not a persisted automated suite.
