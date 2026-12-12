# 2026-12-12 — N15 declarative video edit plan

- Contributor: alex.
- Task: Campaign video quality roadmap N15, `plan_video_edit.py`.
- Added typed context, scene and edit-plan contracts for keep/trim/reorder/overlay/caption/mask-crop and explicit audio actions. Deterministic validation checks source-scene/asset ownership references, source bounds, contiguous output timing, duration, strategy/copy version IDs, evidence IDs, safe-zone bounds, font availability and required non-translation change. The model-facing port returns data only; no shell or FFmpeg command is accepted or executed.
- Files touched: `backend/app/infrastructure/workflows/campaign_generation/nodes/plan_video_edit.py`; this journal entry.
- Architectural decisions: no graph integration, persistence changes or renderer/compiler implementation.
- Checks: no automated tests run or added. Python syntax compilation and `git diff --check` performed.
- Limitations/follow-up: text measurement/overflow, rights records and operation-specific audio/scene constraints belong in N16 preflight and are not claimed here. The context safe zone is supplied by the caller and must come from verified placement rules.
