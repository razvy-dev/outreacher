# 2026-12-12 — N14 localized copy draft

- Contributor: alex.
- Task: Campaign video quality roadmap N14, `draft_localized_copy.py`.
- Added typed approved-strategy context, localized draft and validation result contracts with an injected drafter. Deterministic validation checks target language, claim/evidence references, required disclaimers and prohibited strings; blocked drafts raise a structured exception carrying the validation result, while warnings remain review-required.
- Files touched: `backend/app/infrastructure/workflows/campaign_generation/nodes/draft_localized_copy.py`; this journal entry.
- Architectural decisions: no graph integration, persistence changes or provider selection. Input binds to an exact strategy artifact ID/hash.
- Checks: no automated tests run or added. Python syntax compilation and `git diff --check` performed.
- Limitations/follow-up: validation checks references and literal rules, not semantic claim support or language quality; align copy artifact fields with shared persistence contracts before integration.
