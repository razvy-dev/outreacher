# 2026-12-12 — N21 video compilation contract

- Contributor: alex.
- Task: Campaign video quality roadmap N21, `compile_video.py`.
- Added an isolated orchestration contract that accepts only validated edit plans and completed audio/caption alignment, resolves source/audio assets within the organization, calls a controlled media compiler port, checks output existence/size, computes SHA-256, then delegates private asset persistence with source lineage and metadata.
- Files touched: `backend/app/infrastructure/workflows/campaign_generation/nodes/compile_video.py`; this journal entry.
- Architectural decisions: no graph integration, migration, concrete S3/DB writer, or renderer compiler implementation. The compiler port must enforce pinned FFmpeg and safe argument/resource controls.
- Checks: no automated tests run or added. Python syntax compilation and `git diff --check` passed.
- Limitations/follow-up: actual plan-to-FFmpeg compiler remains an injected service and is not implemented here; output decode validation belongs to N22. Runtime asset ownership and cleanup require concrete adapter verification.
