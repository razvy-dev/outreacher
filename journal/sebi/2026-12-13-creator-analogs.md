# 2026-12-13 Creator analogs (Bonus: source creator role, local analogs, outreach drafts)

Contributor: sebi. Rebuilt from scratch on top of `main`; Alex's reverted attempt (`7e81bb7` / revert `84605be`, only on `origin/production`) was used as reading material only.

## What changed (backend)
- New module `app/modules/creator_analogs/` (router, service, repository, schemas, pipelines, pure verification). No `models.py`: results persist as artifacts `CA01` (source creator role), `CA02` (candidates with five signals and evidence), `CA03` (outreach drafts); job state in `campaign_workflow_attempt`; role confirmation in `campaign_workflow_approval` (gate `creator_role`). No migration.
- Nine routes under `/campaign-workflow-runs/{run_id}/creator-analogs` (tag `campaign-workflow`). Long steps (role proposal, discovery, drafts) run in Taskiq (`app/infrastructure/tasks/creator_analogs.py`, `max_retries=0`); human edits are synchronous with `expected_artifact_id` optimistic concurrency.
- Confirm-before-search is enforced server-side: discovery needs a `confirmed` CA01 plus a matching approval row.
- Emails: the model never outputs one. They come only from regex over pages fetched with the plain public reader (`infrastructure/research/contact_pages.py`, robots.txt honoured, no rendering, obfuscated emails not decoded, social platforms never fetched).
- Small additive edits: `public_web.fetch_public_document`, `CreatorRepository.find_by_*`, `resume.hydrate_state` skips `CA*` artifacts, `api/router.py`, `compose.yaml` (worker and scheduler task lists), three prompt files `campaign_generation/{propose_source_creator_role,extract_creator_candidates,draft_creator_outreach}/v1.0.md`.

## Known limitations
- Expect lower recall, especially for YouTubers: only websites that publish a business email count.
- Search excerpts are provider summaries; follower counts must appear in a cited excerpt or show "unknown".
- Site ownership cannot be proven beyond name in host/title and link provenance.
- If the Taskiq worker is down a job stays "running" until the 15-minute stale threshold.
- Drafts are never sent; there is no send endpoint.
- 2026-12-13 update: the 3-candidate minimum was removed at the user's request. Any verified contactable candidate is shown (status ok); only zero candidates gives the explicit insufficient_evidence result (MIN_CONTACTABLE = 1).
