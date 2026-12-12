# 2026-12-12 — N24 bounded render issue resolution

- Contributor: alex.
- Task: Campaign video quality roadmap N24, `resolve_render_issues.py`.
- Added an isolated resolver that delegates only an explicit allowlist of deterministic defect codes to a repair port, otherwise requests one revised plan and one rerender. It retains original asset/checksum/plan/hash references, stores revised output references separately, and blocks unresolved critical issues or any second rerender request.
- Files touched: `backend/app/infrastructure/workflows/campaign_generation/nodes/resolve_render_issues.py`; this journal entry.
- Architectural decisions: no graph integration, persistence changes or concrete repair/render services. Allowlist is intentionally narrow and new deterministic repairs require explicit review.
- Checks: no automated tests run or added. Python syntax compilation and `git diff --check` passed.
- Limitations/follow-up: ports must ensure revisions are valid under N15 and outputs pass N22 before delivery; subjective cultural issues cannot be automatically repaired or approved.
