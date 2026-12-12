# N26 package_and_export + export endpoints

- Contributor: sebi
- Task: roadmap node N26 `package_and_export` (campaign-video-quality-node-roadmap.md), T37 P0 M5.3 (HTML report + manifest + video download, stored timestamp, reproducible repeated export). Archive packaging (T40) is P1, not done.

## What changed and why

- **Export service** (`app/modules/campaign_workflow/export_service.py`): builds a frozen `ExportManifest` (`schema_version="n26.export.v1"`) from stored workflow rows only.
  - Gate: the final render is the latest N24 artifact, or N21 if there is no N24. The newest `final_output` approval for that artifact must have `decision="approved"` and `artifact_hash == output_hash`. If not, the service raises `AppError(409, "final_approval_required")`. A newer rejection or a newer N24 render re-blocks export.
  - `generated_at` is the stored `created_at` of the final approval. The service never calls `now()`.
  - N26's own artifacts and attempts are excluded. Artifacts, attempts and approvals are cut off at the final approval's timestamp, so later activity cannot change an export of an approved snapshot.
  - Contents:
    - run scope: run, org, campaign, generation, country, `snapshot_input_hash` (`run.input_hash`) and config version
    - the final output, with artifact, node, hash and approval id
    - the video: asset_id, checksum and mime from the gated artifact's `asset_refs`, preferring `video/mp4`
    - pinned artifacts (id, node, schema, input/output hash, created_at), sorted by node then created_at
    - approvals
    - per-node attempt summary: latest status, count, and safe error `code` only. An attempt that had not finished by the approval time reads as `running`, because attempt rows are updated in place.
    - deduplicated evidence refs
    - aggregated `unknowns` (from the payload `unknowns` list) and warnings, prefixed with the node id
    - `sections`: profile_snapshot N01, source_brief N04, adapted_brief N12, localized_copy N14, scene_plan N15, rubric N17, revision_history N18, technical_qa N22, semantic_qa N23, render_resolution N24. Each is either `available` with its artifact id/hash, or `{"status": "unavailable"}`. Nothing is invented.
  - Determinism: datetimes are rendered through one UTC formatter (naive DB values are treated as UTC). All lists are sorted, and the manifest has no volatile fields. `manifest_sha256` is `canonical_hash(manifest.model_dump(mode="json"))`, which equals the sha256 of the canonical JSON bytes and the stored N26 artifact `output_hash`.
  - `render_report_html` produces a deterministic, self-contained HTML report: every value is escaped, CSS is inline, and there are no external resources.
- **Node** (`nodes/package_and_export.py`): a thin node with its own Protocols.
  1. `collect_inputs`
  2. `begin_attempt("N26", input_hash = canonical_hash(pinned artifact (id, output_hash) + final artifact id + approval id or none))`
  3. `build_manifest`
  4. `save_artifact(payload=manifest, schema_version, assets=[mp4 ref], warnings)`
  5. return `{"workflow_artifact_ids": {..., "N26": id}, "current_stage": "N26"}`

  If the approval is missing, the node calls `fail_attempt(code="FINAL_APPROVAL_REQUIRED")` and returns `stage_errors["N26"]`. Re-runs reuse the same artifact through `save_artifact`'s input/output-hash dedupe.
- **Router** (`app/modules/campaign_workflow/export_router.py`, tag `campaign-workflow`, prefix `/campaign-workflow-runs`). It is **not registered** in `app/api/router.py`; the lead will register it.
  - `GET /{run_id}/export` returns `ExportResponse {manifest, manifest_sha256, report_html_available: true, video_download_url | null}`. The signed URL exists only in this wrapper, never in the manifest. It is issued only if the `Asset` row belongs to the current org, its checksum matches the ref, and its status is READY. If any check fails, or storage signing raises `StorageError`, the URL is `null`.
  - `GET /{run_id}/export/report.html` returns `text/html`.
  - A run outside the current organization returns 404 `workflow_run_not_found`. A missing or invalid approval returns 409 `final_approval_required`.
- **Script** `backend/scripts/run_node_package_and_export.py`:
  - `--dry-run` uses in-memory fixture `n26-fixture-v1`, a fake persistence with the same dedupe semantics, and deterministic uuid5 ids.
  - `--live --run-id <uuid> --organization-id <uuid>` uses PostgreSQL and checks that the run belongs to the given organization.

## Files touched

- `backend/app/modules/campaign_workflow/__init__.py` (new, empty)
- `backend/app/modules/campaign_workflow/export_schemas.py` (new)
- `backend/app/modules/campaign_workflow/export_service.py` (new)
- `backend/app/modules/campaign_workflow/export_router.py` (new)
- `backend/app/infrastructure/workflows/campaign_generation/nodes/package_and_export.py` (new)
- `backend/scripts/run_node_package_and_export.py` (new)

The following were not touched: shared contracts (`models.py`, `artifacts.py`, `persistence.py`, `state.py`), `graph.py`, `app/api/router.py` and migrations. No new tables were added.

## Architectural decisions raised to Razvan

These are open and need confirmation at integration time.

- `WorkflowPersistence` has no approvals listing. The export module reads `CampaignWorkflowApproval` with its own read-only query in `SqlExportDataSource`, scoped by run_id. The router has already checked that the run belongs to the org.
- Section-to-node mapping (`REPORT_SECTIONS`) and the final-output preference (N24 over N21) are assumptions about Alex's artifacts. They need to be confirmed when the N21/N24 contracts land.
- Exports are pinned to rows created at or before the final approval timestamp, and N26's own rows are excluded.
- The node needs `workflow_run_id` in graph state, and it is wired after N25 by Razvan.

## Checks run

All checks ran in the backend container.

- `uv run python -m scripts.run_node_package_and_export --dry-run`, run twice in separate processes:
  - Both runs gave the same manifest sha256 `5d34e973…3140`, report.html sha256 `234b6c5a…47f1` and N26 artifact id `702da064…1b32`.
  - Between node run-1 and run-2, an N25 attempt that was open at approval time finishes. The hash does not change.
  - Re-exporting with every datetime stripped to naive gives the same sha.
  - Exactly one N26 artifact row was stored. Its `output_hash` equals the manifest sha256.
  - The 409 / `FINAL_APPROVAL_REQUIRED` path works without approval, and a newer rejection re-blocks export.
- Migration columns are `DateTime(timezone=True)`. `fail_attempt`, `begin_attempt` and `save_artifact` commit on their own, so live attempts are durable.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy` and `uv run ty check` on the 6 files all pass. The repo-wide lint.sh was not used because it has pre-existing failures.
- Router import check: both routes resolve.
- Live: the SQL reader queries run against PostgreSQL (empty results). `--live` with an unknown run gives 404. The DB has 0 workflow runs, so a live end-to-end export was not possible.

## Known limitations, follow-ups and handoffs

- **Depends on Alex**: N21/N24 artifacts must carry the final MP4 in `asset_refs` (`asset_id`, `checksum`, `mime="video/mp4"`). Optionally they can carry `unknowns: list[str]` in the payload and `warnings`. Until those artifacts exist, export always returns 409.
- **Depends on the approvals API built in parallel**: final approvals must be written with `gate="final_output"` against the N24/N21 artifact (`record_human_approval` already enforces this).
- Sections whose nodes are not built yet render as `unavailable`. The manifest records only references and hashes, not artifact payload content. If the report should show brief or QA text, that is a follow-up once their schemas are fixed.
- No frontend UI yet. The routes need registering in `app/api/router.py` (lead), followed by OpenAPI client regeneration.
- Archive/zip package (T40, P1) is out of scope.
