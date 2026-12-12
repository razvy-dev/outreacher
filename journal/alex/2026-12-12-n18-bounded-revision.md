# 2026-12-12 — N18 bounded draft revision

- Contributor: alex.
- Task: Campaign video quality roadmap N18, `revise_draft_once.py`.
- Added a bounded orchestration contract that evaluates the original copy/edit plan, requests at most one copy and optional plan revision, reevaluates it, and returns both versions/evaluations plus issue dispositions. Critical unresolved issues leave the result blocked. Existing revision count 1 cannot trigger another revision.
- Files touched: `backend/app/infrastructure/workflows/campaign_generation/nodes/revise_draft_once.py`; this journal entry.
- Architectural decisions: no graph integration or persistence calls; artifact IDs are accepted/presented for the integrating workflow to persist. Uses injected drafting/planning/evaluation/disposition services.
- Checks: no automated tests run or added. Python syntax compilation and `git diff --check` passed.
- Limitations/follow-up: runtime behavior and provider schema integration remain unverified. Shared artifact persistence must store both drafts and both evaluations before downstream render decisions.
