# Workflow run review UI (stage history, approval gates, export)

- Contributor: sebi
- Task: campaign video roadmap, Sebi section, steps 3–5 (`docs/plans/razvan/campaign-video-quality-node-roadmap.md` L105-119): the UI for N13/N25 review decisions, N26 export, and stage history/error/reuse.

## What changed and why

- Regenerated the hey-api client from the live backend OpenAPI. The diff only **adds** the 5 `campaign-workflow` operations and their types/zod/query helpers (47 types, 5 SDK functions, 9 query helpers, 33 zod schemas). No symbols were removed; the removed-looking hunks in `types.gen.ts` are reorderings. Generating from `http://backend:8000/...` inside the container baked `baseUrl: 'http://backend:8000'` into `client.gen.ts`. I regenerated from a downloaded copy of the spec (a local file), so `client.gen.ts` stays unchanged.
- Added a **Workflow runs** section to the campaign detail page, mounted below the wizard:
  - **Run list**: country name and code, run status, and a pending-gates badge. The badge says "N to review", or "Rejected, needs decision" when the latest decision on the current version was a rejection.
  - **Run detail**:
    - **Header**: market, status, started/finished times, run id, and an explicit Refresh button.
    - **Approval gates**: one panel per pending gate. It shows the exact artifact id and the full output hash the decision is bound to, the full artifact view, and the decision history (each entry tagged "this version" or "older version"). Approve and Reject buttons; reject requires a rationale, checked on the client before any request. Buttons are disabled while a request is in flight, and nothing updates optimistically. The UI sends the `output_hash` of the artifact it rendered.
    - **409/404 mapping**: `stale_artifact_version`, `stale_artifact_hash`, `approval_artifact_mismatch`, `approval_already_decided`, `workflow_artifact_not_found` and `workflow_run_not_found` each get a clear message ("A newer version exists", "The content changed", and so on), and every workflow query is refetched. The message lives in the parent, so it survives the panel remounting after the refetch.
    - **Decided gates**: a gate that is no longer pending shows a compact Approved row with its hash and time.
    - **Stage timeline**: ordered N01…N26, then other prefixes. Only nodes with attempts are shown. Each node shows the latest status, attempt count, elapsed time, provider/model/service/prompt, the safe error code and message, a **Reused** tag, and the payload status (ready/blocked) when the output carries one. A blocked N01 is a *succeeded* attempt, so the payload status is shown next to it. "Attempt history" expands per-attempt input/output/prompt hashes, scalar usage values, the safe error, and a link to the output artifact.
    - **Artifact viewer**: a native select over every stored version (node, label, vN/total, short hash). It shows node, schema version, short hashes (full value on hover, copy button), created_at, warnings, evidence and claims refs, and assets. Image/audio/video assets get a lazy preview through `GET /assets/{id}/url`. The payload renders as readable key/value sections with a collapsible raw JSON fallback. For N01 there is a prominent ready/blocked box with every blocker (code, field, message) plus the frozen-input counts.
    - **Export panel**:
      - 409 `final_approval_required` shows a neutral "Final approval required" state with no controls.
      - On 200 it shows the manifest SHA-256, schema, generated_at, the final output node and hash, and an **Open report** link (a same-origin link to `.../export/report.html` that opens in a new tab). It also shows the video download link when `video_download_url` is set, otherwise "No verified video asset", plus warnings, unknowns, and every section marked available (with hash) or unavailable.
  - Loading, empty and error states (with retry) for the run list, the run detail, the export and asset URLs.
- **Gate-order guard (UI only)**: while the strategy gate is pending, the final-output panel is shown but its decision buttons are disabled, with the note "Decide the strategy approval first". The API does not enforce gate order (see API gaps). This keeps the UI from offering a control that skips the strategy gate.
- **Review stability**: workflow queries never refetch on window focus, reconnect or an interval, so the content and hash cannot change under a reviewer right before they click. Users refresh explicitly, and every decision or conflict invalidates the workflow queries.
- **Redaction**: the API passes `payload` and `usage` through as stored. As defense in depth, the UI hides keys that look like credentials or hidden reasoning (`api_key`, `secret`, `password`, `authorization`, `cookie`, `access_token`/`refresh_token`, `private_key`, `reasoning`, `chain_of_thought`, `thinking`, `scratchpad`). The hiding applies in both the key/value view and the raw JSON, and the view states how many fields were hidden.

## Files touched

- `frontend/src/lib/api/generated/*` (regenerated; additions only)
- `frontend/src/app/(protected)/dashboard/campaigns/[campaignId]/page.tsx` (mounts the section only)
- `frontend/src/hooks/use-campaign-workflow.ts` (new)
- `frontend/src/components/campaigns/workflow/` (new): `campaign-workflow-runs.tsx`, `workflow-run-detail.tsx`, `approval-gates.tsx`, `approval-panel.tsx`, `stage-timeline.tsx`, `artifact-viewer.tsx`, `artifact-details.tsx`, `snapshot-summary.tsx`, `payload-view.tsx`, `asset-refs.tsx`, `export-panel.tsx`, `workflow-ui.tsx`, `workflow-utils.ts`

- `output/playwright/workflow-01…12-*.jpg` (verification screenshots)
- this journal entry

No backend code was changed.

## Architectural decisions raised to Razvan

- None that change contracts. Two UI-side policies should be confirmed:
  1. The final gate is locked in the UI while the strategy gate is pending. The backend should enforce this too.
  2. Client-side redaction of credential- and reasoning-like keys.

## Checks run

- `npx eslint` (what `npm run lint` runs; whole frontend) exits 0; `npx tsc --noEmit` exits 0. Both were also clean before the change.
- **Bug found in review and fixed**: after a decision, the rationale text stayed in the textarea. A rejected version stays pending under the same panel key, so a later Approve on that version sent the rejection text as the approval's rationale; the first Moldova pass recorded one approval that way before the scratch rows were deleted. Fix: clear the rationale after every successful decision. Re-verified on a fresh scratch run: reject with a rationale, the textarea emptied, approve the same version, and `campaign_workflow_approval` showed `rejected` with the rationale and `approved` with a NULL rationale. That scratch set (2 generations, 2 runs, 2 approvals) was also deleted by id, and all counts are back to baseline.
- `git fetch origin` was not run (the brief kept Git read-only). The ownership check relied on the local journals and the brief.
- Browser verification used the Claude desktop built-in browser pane against `http://localhost:3000`, logged in as the demo NIBIRU account. **No Playwright installation was available**: no node/npx on the host, no `ms-playwright` cache, and none in the containers. The repo's `.agents/skills/playwright/scripts/playwright_cli.sh` would download `@playwright/cli` and browsers through npx, which was not done without approval. Screenshots are the pane's own captures (800 px wide JPEG), copied to `output/playwright/`:
  - Run list with pending badges (MD "2 to review", BG "1 to review"): `workflow-01-run-list-desktop.jpg`
  - Timeline: N01 Succeeded + **Blocked**; N02 attempt 1 failed with `FIXTURE_PROVIDER_TIMEOUT`, attempt 3 **Reused output**: `workflow-02-stage-timeline-desktop.jpg`
  - Real N01 blocked snapshot (blockers `source_campaign_missing`, `target_country_not_selected`): `workflow-03-n01-blocked-artifact-desktop.jpg`
  - Reject with an empty rationale shows an inline error. **No request was sent** (no `approvals` request in the network log, approval count stayed 0): `workflow-04-reject-without-rationale-blocked.jpg`
  - Stale flow: page loaded, a newer N12 was seeded in the background, then Approve was clicked → POST 409 `stale_artifact_version` → the "A newer version exists" message appeared and the panel reloaded to v2 of 2: `workflow-05-stale-version-409.jpg`
  - Approving the current version gave 201, the Bulgaria pending badge cleared, and the gate showed Approved with its hash: `workflow-06-strategy-approved-badge-cleared.jpg`
  - Gate-order guard: with strategy pending, the final-output buttons were disabled (checked in the DOM): `workflow-07-final-gate-locked-until-strategy.jpg`
  - Reject with a rationale gave 201; the badge showed "Rejected, needs decision" and the history listed the rejection (this version) and an earlier approval (older version): `workflow-08-strategy-rejected-with-rationale.jpg`
  - Approving strategy v2, then the final output (fixture N21), unlocked the export: manifest hash, Open report (`report.html` returned 200 text/html through the same-origin rewrite), "No verified video asset", warnings and unknowns: `workflow-09-export-available.jpg`, `workflow-10-export-sections.jpg`
  - Mobile (375×812): run list `workflow-11-run-list-mobile.jpg`; export 409 "Final approval required" (`GET .../export` returned 409 `final_approval_required`): `workflow-12-export-409-mobile.jpg`
  - `run_node_approval_gates.py --live` run twice on the BG run gave N13 attempts #1 and #2 with the same output artifact. That run was deleted before a screenshot was taken.
  - After cleanup, the page shows the "No workflow runs for this campaign yet" empty state.
  - The console showed only the browser's expected "409 Conflict" resource logs; no React errors.
- **Scratch data**:
  - Baseline counts were all 0: run, artifact, approval, attempt, generation, artifact_evidence, outbox and budget_entry; `campaign` was 10.
  - A throwaway script (scratchpad only, not committed) created 2 `campaign_country_generation` rows on the existing NIBIRU campaign "Beach, Please! 2027 la NIBIRU". They were labelled `SCRATCH sebi workflow-ui fixture` in `error_message`/`rationale`, with an inert status `failed` (nothing polls generations).
  - The same script created 2 runs through `WorkflowPersistence.create_or_get_run`, ran the real N01 node, and added fixture N02/N21 attempts and artifacts (provider `fixture`, warnings say "fixture artifact"). N12 versions were seeded with `--seed-fixture-n12`. No campaign rows were created.
  - Everything was deleted by recorded id: 5 approvals, then 2 runs (cascading artifacts, attempts and evidence), then 2 generations. All counts are back to baseline (0 everywhere, `campaign` 10).

## Known limitations, follow-ups, handoffs

- **API gaps (for Razvan)**:
  1. Gate order is not enforced server-side: `final_output` is pending and approvable whenever an N21/N24 artifact exists, even while strategy is pending. The UI locks it, but the backend should reject it.
  2. `attempt.usage` and `artifact.payload` are passed through unfiltered. The UI redacts suspicious keys; a server-side allowlist would be stronger.
  3. There is no `reused` flag on attempts, so the UI derives it: an attempt whose output artifact ids were all produced by an earlier attempt of the same node.
  4. The run list's `status` becomes `paused` after any decision (known issue 1 from the N13/N25 journal). The UI reads `pending_gates` for review state and shows the raw status as-is.
  5. There is no asset-metadata listing for a run's `asset_refs` (name, duration, status), so previews rely on the `mime` in `asset_refs` plus `GET /assets/{id}/url`.
- Media preview is wired but unverified: no fixture had real `asset_refs`. Same for `video_download_url` (always null without a READY asset).
- Transcript/scene correction UI (roadmap step 6) and experiment comparisons are out of scope here.
