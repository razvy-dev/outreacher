# N01 validate_and_snapshot

- Contributor: sebi
- Task: N01 `validate_and_snapshot` (campaign video roadmap, `docs/plans/razvan/campaign-video-quality-node-roadmap.md`, section A; Sebi assigned nodes N01/N13/N25/N26).

## What changed and why
- Added the N01 domain service `CampaignSnapshotService` (sync, takes a `Session`). It loads organization-scoped facts for a country generation run and passes them to a pure evaluator `evaluate_snapshot(generation_input, facts)`. The evaluator collects every blocker (it does not stop at the first) and freezes references. Missing data is never replaced with current or default values.
  - Blockers: campaign missing or in another org; organization missing or in a deletion state; campaign not a country version (`source_campaign_id` is null); source campaign missing or in another org; `campaign_country_generation` row missing or not matching campaign+country; target country missing or not a `campaign_target_country`; source input version missing; objective missing; original text empty; `input_version_mismatch` when the latest saved input (text/objective/source country/language) differs from the run input; linked product in another org; no owned products; input/source-short asset in another org, not `ready`, or missing checksum/mime; `source_shorts_mismatch` when the source campaign's shorts differ from `generation_input.shorts`.
  - Warnings (not blockers): `target_language_missing`, `organization_profile_missing`, `source_media_missing` (text-only path).
  - Resolution follows `_load_generation_input`: the input version is the source campaign's latest `CampaignInputVersion`. Products come from `CampaignProduct` on the source campaign. Assets are that version's `CampaignInputAsset` rows plus the source campaign's short assets. Rows from other organizations carry only their id, and the loader stops reading as soon as the campaign is outside the tenant.
  - Frozen refs: input version id/campaign/version plus a hash of the original text (the text itself is not copied). Each product gets a `canonical_hash` of name, description, price, event dates, venue, venue address and its sorted price tiers. The profile gets id plus a hash of description, positioning and sorted market ids. Assets get id, checksum, mime, role (`input_asset`/`source_short`) and short id. Also frozen: source/target country and language codes and the objective. Every list is sorted and the payload has no wall-clock fields, so retries produce the same output hash and `save_artifact` dedupes them.
- Added the thin node `build_validate_and_snapshot_node(*, persistence, snapshot_service)`. Narrow Protocols `SnapshotPersistencePort` (`get_run`, `begin_attempt`, `save_artifact`, `fail_attempt`) and `SnapshotServicePort` (`snapshot`) are defined in the node module. Flow:
  1. `get_run`
  2. `begin_attempt(node_id="N01", input_hash=canonical_hash(run.snapshot), service_version="n01-snapshot-service-1")`
  3. Run-scope check: org/campaign/generation must match the state input, else `SNAPSHOT_RUN_MISMATCH` and the attempt is failed.
  4. Call the service.
  5. `save_artifact(payload, schema_version="n01.snapshot.v1", assets=[AssetReference...], warnings=...)`

  The node returns only `workflow_artifact_ids["N01"]`, `node_outputs["N01"]` (status, blocker codes, counts, output hash) and `current_stage`. A blocked result is still persisted and also returns `stage_errors={"N01": "SNAPSHOT_BLOCKED"}`. On an unexpected exception the node calls `fail_attempt` with the safe code `SNAPSHOT_UNEXPECTED_ERROR` inside its own guarded try, and logs only the exception class name. Missing state returns `SNAPSHOT_STATE_INVALID`. The service rolls back the session if loading fails, so the failure record can still commit.
- Added `backend/scripts/run_node_validate_and_snapshot.py`:
  - `--dry-run [--fixture ready|blocked|error|all]` runs the real node and real evaluator on sanitized in-code fixtures (`n01-fixture-v1`) with in-memory persistence. It prints the contract output and a PASS/FAIL contract check per fixture, and touches no database.
  - `--live --campaign-id --generation-id` requires both ids. It builds the input with the existing loader, runs `WorkflowPersistence.create_or_get_run`, runs the node, and prints the run id, attempt status/service version/elapsed, artifact id, blockers and warnings.

## Files touched
- `backend/app/modules/campaign_workflow/snapshot_service.py` (new; the package and `__init__.py` already existed from another agent and were not touched)
- `backend/app/infrastructure/workflows/campaign_generation/nodes/validate_and_snapshot.py` (new)
- `backend/scripts/run_node_validate_and_snapshot.py` (new)
- `journal/sebi/2026-12-12-n01-validate-and-snapshot.md` (this file)
- No shared contracts, `graph.py`, router or migrations edited. No new tables.

## Raised to Razvan (open)
1. `save_artifact` always marks the attempt `succeeded`, so a blocked N01 snapshot shows as a succeeded attempt. The blocked signal exists only in the artifact payload (`status`) and in `stage_errors`. Consider a validated-but-blocked attempt status or flag.
2. N01's `input_hash` is `canonical_hash(run.snapshot)`. The run snapshot does not include product, profile or asset state, so the same input hash can produce different N01 outputs. `save_artifact` dedupes on output hash too, so this creates a new artifact rather than reusing a stale one. Reuse logic must still not treat "same input hash" as "same N01 output".
3. `CountryGenerationInput` / `run.snapshot` carries no `campaign_input_version_id` or `source_campaign_id`. N01 has to re-resolve "latest source input version" and detect drift by comparing fields (`input_version_mismatch`). Adding the version id to the run input would make this exact.
4. `_load_generation_input` has side effects: it sets the generation row to RUNNING, clears its error, commits, and ensures short-generation rows. The live script calls it as instructed, and this is documented in the script docstring. A read-only builder would suit node scripts better.
5. `run.snapshot` stores the full `original_text` and transcripts in `campaign_workflow_run`. N01 itself stores only a hash.
6. Reducers: N01 returns `workflow_artifact_ids`, `node_outputs` and `stage_errors` as single-key dicts. These need merge reducers at graph composition.

## Checks run
All checks ran in the backend container (`docker compose exec -T backend sh -c '...'`, cwd `/app`).
- `uv run python -m scripts.run_node_validate_and_snapshot --dry-run`: 3/3 contract checks PASS.
  - ready: attempt succeeded, artifact `n01.snapshot.v1`, 1 asset ref, warning `target_language_missing`.
  - blocked: artifact persisted with `input_version_mismatch`, `product_organization_mismatch`, `products_missing`, `asset_not_ready`, `asset_checksum_missing`, and warnings for missing language and profile; state has `stage_errors.N01=SNAPSHOT_BLOCKED`.
  - error: attempt failed with `SNAPSHOT_UNEXPECTED_ERROR`, no artifact; the log line holds only `RuntimeError`.
- `uv run ruff check <3 files>`: passed. `uv run ruff format --check <3 files>`: passed.
- `uv run mypy <3 files>` (strict, with and without `--follow-imports=silent`): no issues. `uv run ty check <3 files>`: passed.
- Live:
  - `--live --campaign-id 0000…0001 --generation-id 0000…0002` printed "BLOCKED before N01: no campaign_country_generation row…" and exited 2.
  - `--live` without `--generation-id` gave an argparse error.
  - The local DB has 0 country (child) campaigns, so a committed live N01 run is impossible whatever generation rows exist. Another agent briefly created generation rows, but they were on campaign `fe636e43` (`source_campaign_id` null), where the loader returns `None` before N01. They were also deleted before my run, which reported the same guard message.
- Uncommitted live check (ad-hoc, not committed):
  - Setup: in one session, flushed (not committed) a temporary child campaign of source `4eeaeb20…` with a `DE` target country and a generation row, and built the `CountryGenerationInput` by hand from the source's latest input version and its shorts.
  - Ran the real node with the real `CampaignSnapshotService(session)` and the script's in-memory persistence, then rolled back.
  - Result: attempt succeeded, status `ready`, input version 1, 1 product, 10 `source_short` asset refs, profile frozen, only warning `target_language_missing`.
  - A rerun gave an identical output hash.
  - Afterwards the DB had 0 probe rows.
- Read-only probe (ad-hoc, not committed) of `CampaignSnapshotService` against the 10 existing campaigns: the profile/product/asset/short queries and the full `snapshot()` executed. All 10 were correctly blocked as `source_campaign_missing`, `generation_not_found` and `target_country_not_selected`. The probe rolled back and wrote nothing.

## Limitations and handoffs
- A process that flushes these models must import the full model set (country/language) first. The worker and the `--live` script do this by importing the tasks module.
- The live end-to-end path needs a country campaign (`source_campaign_id` set) with a `campaign_country_generation` row. Create one through the normal internationalization flow, then run `--live` with both ids.
- No baseline/compare mode: N01 is deterministic with no prompt or model, so comparison reduces to output-hash equality.
- N02 (Alex) should consume `assets` with `role="source_short"` from the N01 artifact. Downstream nodes should read frozen refs from the artifact (by `workflow_artifact_ids["N01"]`), not from current tables.
