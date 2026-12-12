# 2026-12-12 — N13/N25 approval gates and workflow run API

- **Contributor:** sebi
- **Task:** Campaign video roadmap N13 `await_strategy_approval`, N25 `await_final_review`, plus the run/approval API (Sebi plan step 3, partial step 5).

## What changed and why

- New `campaign_workflow` module files (router not registered; the lead registers it in `app/api/router.py`):
  - `GET /campaign-workflow-runs/?campaign_id=<uuid>` lists runs for a campaign in the current organization. Each run has id, campaign/generation id, country, status, config version, `pending_gates`, and started/finished/created times.
  - `GET /campaign-workflow-runs/{run_id}` returns run detail: attempts (versions, timings, safe `{code,message}` error), artifacts (payload, asset/claim/evidence refs, warnings, hashes), approvals, and `pending_gates`. Snapshot, budget and lease fields are not exposed.
  - `POST /campaign-workflow-runs/{run_id}/approvals` takes `{artifact_id, artifact_hash, gate, decision: approved|rejected, rationale?}` and returns 201 with the approval. It calls `WorkflowPersistence.record_human_approval` with `current_user.id`.
- Stale-review and authorization rules, enforced in the service:
  - A run from another organization returns 404 `workflow_run_not_found`. The service checks `run.organization_id == current_organization.id` because `get_run` has no org check, and the owner check in `record_human_approval` passes across every org a user owns. The admin user owns 7.
  - Rejection needs a non-blank rationale, else 422 `approval_rationale_required`.
  - An artifact outside the run returns 404. Wrong gate/node returns 409 `approval_artifact_mismatch`.
  - `artifact_hash` different from the stored `output_hash` returns 409 `stale_artifact_hash`.
  - An artifact that is not the current gate artifact returns 409 `stale_artifact_version`. The current gate artifact is the latest N12 for strategy, and for final_output the latest N24, else the latest N21.
  - A new decision on a version that is already approved returns 409 `approval_already_decided`. A rejected version can still get a later decision; the latest decision wins, which matches `has_approval` and the node rule.
- The current gate artifact and the latest decision come from one shared helper, `WorkflowGateStore` in `service.py`. It is a read-only subclass of `WorkflowPersistence` and adds `get_run_artifact`, `current_gate_artifact`, `latest_gate_decision` and `list_approvals`. The API's pending-gate list, its stale checks and the gate nodes all use it, so they cannot disagree. Ordering is `created_at desc, id desc`.
- Gate nodes:
  - `nodes/approval_gate.py` holds the shared step and the `ApprovalGatePort` Protocol. The Protocol deliberately has no approval mutation.
  - `nodes/await_strategy_approval.py` is N13: gate `strategy`, source `N12`, schema `n13.gate.v1`.
  - `nodes/await_final_review.py` is N25: gate `final_output`, source `N24`, then `N21`, schema `n25.gate.v1`.
- Gate node outcomes:
  - Run id missing: `stage_errors[node]=GATE_RUN_MISSING`.
  - Gated artifact id missing from state or not in the run: `GATE_ARTIFACT_MISSING`.
  - State points at an older version than the current gate artifact: `GATE_ARTIFACT_STALE`. This check is my addition.
  - No decision: `{"current_stage": "awaiting_strategy_approval" | "awaiting_final_review"}`, with no attempt and no artifact written.
  - Approved for the exact hash: `begin_attempt` (input hash covers gate, artifact id/hash and approval id), then `save_artifact` with `{gate, artifact_id, artifact_hash, approval_id, decision, decided_at}`. Returns `current_stage=<node>` and merges `workflow_artifact_ids[<node>]`.
  - Latest decision rejected: `begin_attempt`, then `fail_attempt(STRATEGY_REJECTED | FINAL_OUTPUT_REJECTED)`. Returns `stage_errors[<node>]` with that code.
  - Nodes never write approvals and never change run status.
- Script `backend/scripts/run_node_approval_gates.py` has three modes. `--organization-id` is required for live and seed, per the AGENTS.md live-mode rule:
  - `--dry-run`: in-memory fakes.
  - `--live --organization-id --run-id`: runs N13 and N25 against a real run.
  - `--seed-fixture-n12 --organization-id --run-id`: saves a fixture N12 artifact marked `"fixture": true` with schema `fixture.n12.v0`, provider `fixture` and a warning.
  - Live and seed refuse a run outside the given organization. The script never creates approvals.

## Files touched

- `backend/app/modules/campaign_workflow/{schemas.py,service.py,router.py}`. I did not touch the existing `__init__.py` or the other agents' `export_*`/`snapshot_service.py` files.
- `backend/app/infrastructure/workflows/campaign_generation/nodes/{approval_gate.py,await_strategy_approval.py,await_final_review.py}`
- `backend/scripts/run_node_approval_gates.py`
- No edits to `graph.py`, `persistence.py`, `models.py`, `artifacts.py`, `state.py`, `app/api/router.py` or migrations. No new tables.

## Architectural decisions raised to Razvan (open)

1. **`record_human_approval` sets `run.status = PAUSED` after every decision**, approved or rejected. This looks inverted: the run should pause while awaiting review and resume after approval. Not changed. Confirmed live: after an approval the run reads `paused`.
2. **Who creates the run?** No app code calls `create_or_get_run` today. The only caller is the N01 script `backend/scripts/run_node_validate_and_snapshot.py`, which another agent is adding in parallel. The Taskiq country generation path does not create runs, so the API lists nothing in normal use until orchestration does.
3. **What happens after a rejection?** N13 reports `STRATEGY_REJECTED` as a stage error. Does the graph route back to N12 for a new strategy version, using the rejection rationale as input? Each new N12 version gets a fresh review and the old decision stays bound to the old hash. The same question applies to N25 after `FINAL_OUTPUT_REJECTED` (back to N19/N24?).
4. An approval is final for its exact version (`approval_already_decided`), because the graph may already have moved on. A rejection can be followed by a later decision on the same hash, and the latest decision wins. Rejected versions stay in `pending_gates` with `latest_decision: "rejected"`, so the UI can still act on them. Concurrent POSTs are not blocked at the DB level because there is no unique constraint on the approval table.
7. Graph wiring: when a gate passes it returns no `stage_errors`. The state has no reducer, so an earlier `stage_errors["N13"]` (for example from a rejected version) survives after a later version passes. Integration should clear it.
5. `GATE_ARTIFACT_STALE` covers this case: an approval was recorded for version A, N12 then produced version B, and graph state still points at A. The node errors instead of passing A. Razvan should confirm this is the intended behavior.
6. Edge case: `save_artifact` deduplicates identical payloads and keeps the old `created_at`. If N12 returns to an earlier identical output, "latest by created_at" may not match the latest attempt. This is acceptable for now. Switching to attempt-based recency would need a persistence decision.

## Checks run

- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy` and `uv run ty check` on the 7 files: all pass.
- `uv run python -c "from app.modules.campaign_workflow.router import router"` exposes `GET /campaign-workflow-runs/`, `GET /campaign-workflow-runs/{run_id}` and `POST /campaign-workflow-runs/{run_id}/approvals`.
- `uv run python scripts/run_node_approval_gates.py --dry-run` shows all seven outcomes: N13 awaiting, approved and rejected; N25 approved (N24 preferred over N21) and rejected; missing artifact; stale state.
- Live check against the local DB. There were no runs, so a throwaway scratch script (not committed) created a fixture generation and called `create_or_get_run` for the demo org. Then:
  - `--live` with no N12 gave `GATE_ARTIFACT_MISSING` for both nodes.
  - With the wrong `--organization-id` the script refused (exit 2).
  - Seeding two fixture N12 artifacts and running `--live` gave `awaiting_strategy_approval`.
- HTTP checks used the real `app.main` app with this router mounted on a scratch uvicorn (port 8099 inside the container) and real session-cookie auth:
  - Anonymous request: 401.
  - Owner list: 200 with a pending strategy gate. Other-org user list: 200, empty.
  - Other-org user detail and POST: 404.
  - Wrong hash: 409 `stale_artifact_hash`. Older N12 version: 409 `stale_artifact_version`. Wrong gate: 409 `approval_artifact_mismatch`.
  - Blank rejection rationale: 422 `approval_rationale_required`. Invalid decision: 422. Unknown artifact: 404.
  - Approve the current version: 201. A repeat decision on the approved version: 409 `approval_already_decided`.
  - Detail then showed no pending gates and run status `paused` (known issue 1).
  - `--live` then gave an N13 succeeded attempt plus an `n13.gate.v1` artifact. A rerun created attempt #2 and reused the same artifact.
- Rejection path on a second fixture run: POST rejected with a rationale gave 201, and pending gates show `latest_decision: "rejected"`. `--live` then recorded a failed N13 attempt `STRATEGY_REJECTED`.
- Re-verified after relaxing the guard, on two fresh fixture runs:
  - Approved run: a repeat decision returns 409, and `--live` passes N13.
  - Rejected run: a later approve on the same hash returns 201, pending gates become empty, and `--live` passes N13.
- All scratch fixture rows (4 runs plus cascaded artifacts, attempts and approvals, and 4 generations) were deleted afterwards. The local DB is back to 0 workflow runs and 0 generations.

## Limitations and handoffs

- N25 is verified only in dry-run. No real N21/N24 artifacts exist, and the seed option covers only N12 as requested.
- The router is not registered, and the frontend OpenAPI client is not regenerated. The lead should do both after registering it. Operation ids will be `campaign-workflow-<function name>`.
- Graph wiring for N13/N25 (pause/resume on `awaiting_*`, rejection routing) belongs to Razvan. Wire them with `build_await_strategy_approval_node(WorkflowGateStore(session))` and `build_await_final_review_node(...)`.
- Review UI (artifact display, playable media, decision form) is not built yet. It should call these endpoints and echo the artifact's `output_hash` as `artifact_hash`.

## Follow-up (same day, lead)

- Router and export router registered in `backend/app/api/router.py`; frontend client regenerated (see `2026-12-12-workflow-run-review-ui.md`).
- Gate order now enforced server-side: `POST /campaign-workflow-runs/{run_id}/approvals` with `gate="final_output"` returns 409 `strategy_approval_required` unless the current N12 artifact has an approved strategy decision (`CampaignWorkflowService._require_strategy_approved`). Previously only the UI blocked it. Checked with ruff, mypy and the approval-gates dry-run.
