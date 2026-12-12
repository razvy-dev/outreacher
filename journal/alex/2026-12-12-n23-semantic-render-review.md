# 2026-12-12 — N23 semantic render review

- Contributor: alex.
- Task: Campaign video quality roadmap N23, `review_render_semantically.py`.
- Added typed review input/output for sampled rendered frames, expected language/copy/claims/brand constraints/cultural cautions and audio transcript. The injected reviewer returns located, confidence-labeled issues; adapter canonicalizes issue timestamps and scene indices against supplied frame samples and always marks review advisory/human review required when no concrete issue is found.
- Files touched: `backend/app/infrastructure/workflows/campaign_generation/nodes/review_render_semantically.py`; this journal entry.
- Architectural decisions: no graph integration, persistence changes, or model/provider selection. Automated cultural review cannot approve delivery.
- Checks: no automated tests run or added. Python syntax compilation and `git diff --check` passed.
- Limitations/follow-up: frame sampling and secure asset access are injected/upstream; provider issue precision and evidence quality require human calibration. Final review gate remains N25.
