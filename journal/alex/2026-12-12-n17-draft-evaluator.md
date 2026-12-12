# 2026-12-12 — N17 draft evaluation contract

- Contributor: alex.
- Task: Campaign video quality roadmap N17, `evaluate_draft.py`.
- Added isolated typed inputs/results for the fixed seven-dimension 0–2 rubric, evidence-linked findings, actionable issues and paid-ad checks. The async evaluator accepts an injected structured-output provider, then deterministically blocks missing required copy, absent mandatory disclaimers, unapproved claim references, prohibited text patterns and upstream critical issues. Unverified placement remains a warning/review state.
- Files touched: `backend/app/infrastructure/workflows/campaign_generation/nodes/evaluate_draft.py`; this journal entry.
- Architectural decisions: no graph integration, persistence/schema migration or provider adapter added. Evaluation remains advisory; scores are not performance forecasts.
- Checks: no automated tests run or added. Python syntax compilation and `git diff --check` performed.
- Limitations/follow-up: contract is isolated and must be aligned with the approved strategy/copy/edit-plan artifact schemas before workflow integration. Exact mandatory disclaimer checking currently targets the body field.
