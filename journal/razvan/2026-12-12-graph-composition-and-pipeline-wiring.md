# Graph composition (N01-N26) and campaign pipeline wiring

- Contributor: razvan (workflow integrator)
- Task: compose the full campaign graph, resume after human gates, wire the
  Taskiq country job, operator script.

## What changed and why

- **State reducers** (`campaign_generation/state.py`): `node_outputs` /
  `workflow_artifact_ids` are now per-key last-write-wins (the N18 -> N16/N17
  revision loop and the N24 rerender re-check legitimately overwrite node
  keys; parallel branches write disjoint keys). `stage_errors` is a dict merge
  (a `None` value clears a key), `current_stage` / `resume_from` are
  last-write (N05 and N08-N11 write `current_stage` in the same superstep),
  `revision_count` / `rerender_count` are additive counters.
- **Topology** (`campaign_generation/topology.py`, new): pure
  `compose_campaign_graph(nodes)` with every edge/router, node names
  `N01_validate_and_snapshot` ... `N26_package_and_export`, a guard per node
  (unexpected exception -> `stage_errors[node]`, traceback logged with
  `exc_info=True`), `RECURSION_LIMIT = 80`, `stub_nodes()` for drawing.
- **Graph** (`campaign_generation/graph.py`): `build_campaign_generation_graph(deps)`
  builds the real factories (`build_graph_nodes`) and composes them. Sibling
  packages are imported directly from `creative`, `media_analysis`,
  `media_render` with the agreed names (all names matched at the time of check).
- **Resume** (`campaign_generation/resume.py`, new): `plan_resume` decides the
  entry from persisted gate decisions; `hydrate_state` rebuilds state from the
  newest artifact per node (`created_at desc, id desc`, same ordering as the
  gate lookups so N13/N25 never report `GATE_ARTIFACT_STALE`) plus
  `run.snapshot`. Re-entering at N13 keeps only N01-N12 outputs.
- **Persistence**: `record_human_approval` no longer sets PAUSED after a
  decision and accepts `on_recorded` to stage rows in the same commit; new
  `set_run_status`, `latest_artifacts_by_node`, `find_run_for_short`.
- **Approval API** (`campaign_workflow/service.py`): an *approved* decision
  stages an outbox row `resume:{run_id}:{approval_id}` (task
  `campaign_workflow.resume_run`) atomically with the approval. Rejections do
  not resume; the run stays PAUSED (a later decision on the same hash is
  allowed by the API).
- **Outbox** (`tasks/campaign_outbox.py`): `add_run_resume`, task-name
  constants. Claim/finish/fail logic unchanged.
- **Tasks** (`tasks/campaign_internationalization.py`): legacy two-node graph,
  MCP draft prompts and the ElevenLabs/`generate_video_bytes` render path are
  removed. `run_country_pipeline` resolves the target language (country
  default language -> ISO 639-1 via new `modules/country/iso639.py`, stored on
  `CampaignCountryGeneration`), then per source Short creates/reuses one run
  (normalized input: one focus Short, status/saved drafts fixed so retries hash
  to the same run), leases it for `CAMPAIGN_WORKFLOW_LEASE_SECONDS`, builds
  `CampaignGraphDeps` (AI client, Gemini key, storage, prompt service, temp
  work dir removed afterwards) and invokes the graph. New task
  `resume_campaign_workflow_run(outbox_id)`; the dispatcher routes outbox rows
  by `task_name`. `_load_generation_input` is kept (used by scripts).
- **N01** returns its full persisted payload in `node_outputs["N01"]`.
- **N16 / N22 (media_validation.py)**: see decisions below.
- **Operator script** `backend/scripts/run_campaign_pipeline.py`.
- **Mermaid** `docs/plans/razvan/campaign-graph.mmd` (compiled from the real
  factories with fake deps: 30 nodes incl. START/END/joins, 64 edges).

## Decisions (integration, raised here for review)

1. **Parallel groups.** A: after N01, [N02 -> N03 -> N04] beside N05 (N05 only
   reads `generation_input`), joined by the *deferred* node `J01`, which fires
   once after both branches settle (also on the text-only route) and routes to
   N06 or END if any of N02-N05 failed. B: N08/N09/N10/N11 fan out after N07,
   list-join at `J02`, END if any branch failed. The roadmap Mermaid draws
   N02-N04 before N05; the brief's parallel form is used.
2. **N14 -> N15 sequential** (N15 consumes N14 captions), unlike the roadmap's
   "may run concurrently".
3. **Revision loop.** N16 -> N17 -> N18 always runs once (N18 itself returns
   `not_needed` / `revised` / `blocked` / `strategy_change_required`).
   `revised` -> N16 -> N17 again; N16 still blocked or N17 `blocked` after the
   revision -> END. `strategy_change_required` -> END (needs a new N12 and a
   human decision; no automatic loop back to N12 yet).
4. **Render loop.** N22 -> N23 -> N24; N24 `rerendered` -> N22 -> N23 -> N25
   (N24 never runs twice; `rerender_count` bounds it). N22 `failed` after the
   rerender -> END. The roadmap routes the rerender to N16; the brief's
   N22/N23 re-check is used.
5. **Text-only route** (no Short): N01 -> N05 -> ... -> N13 -> N14 -> N17 ->
   N18 -> (N17) -> END = success. N25/N26 need a rendered video artifact, so
   they are skipped. The country job still requires Shorts
   (`source_campaign_shorts_missing`), so this route is only reachable for
   runs created without Shorts.
6. **Rights (N16).** Org-owned, READY assets without an explicit attestation
   produce an `asset_rights` *warning* instead of a blocker; N01 does not
   fabricate a user attestation (human decisions stay separate records).
7. **N16 text measurement and placement.** No pre-render font/text
   measurement service and no captured platform/placement exist, so every
   captioned plan and every run was blocked. Both are now warnings (post-render
   checks N22/N23 and the human final review cover them).
8. **N18 revision promotion.** N18 persists the revised copy/EDL as new
   N14/N15 artifact versions and returns them inside its payload. The graph's
   N18 wrapper promotes them into `node_outputs` / `workflow_artifact_ids`
   under N14/N15, so every reader (N16, N19 voiceover, N20/N21/N24 via
   `media_render.common.read_edit_decision_list`, which reads N15 directly)
   uses the revised version -- the same thing resume hydration rebuilds.
   **N16 also reads the N18 revised plan** (`node_outputs["N18"]["revised_edit"]`)
   when present. **N22** reads the render from `payload["video"]["asset_id"]`
   (runtime contract) with fallback to the older `video_asset_id` keys.
9. **Status mapping** (no enum change; the non-native enum column is sized to
   existing values): run SUCCEEDED -> Short READY with copy + final video (N24
   `video` else N21 `video`), country copy from the first finished run's
   `legacy_campaign_draft` (N18 `revised_copy` preferred over N14); run PAUSED
   at a gate -> Short RUNNING, no error; FAILED/blocked -> Short FAILED with a
   safe code (`N16_blocked`, `N03:NODE_EXCEPTION`, ...). Country READY when all
   Shorts READY, FAILED when none running and one failed, else RUNNING.
10. **Run reuse.** A country job skips runs PAUSED at a gate (the resume job
    owns them) and reuses SUCCEEDED runs; RUNNING/FAILED runs with the same
    normalized input are re-invoked from N01 on the same run row.

11. **Failure handling.** The node guard rolls back the shared session
    (`on_error=deps.session.rollback`) and `_execute_run` rolls back again
    before recording run status, so a node DB error cannot strand the lease.

## Checks run

- `ruff check`, `ruff format --check`, `ty check` (new modules + tasks +
  script) on touched files: pass. `mypy`:
  only pre-existing errors remain (`campaign_outbox.py` L80/92/111/117,
  `media_validation.py` L201/351/710/713 -- untouched lines).
- `uv run python -c "from ...graph import build_campaign_generation_graph"`:
  ok. Real factories compile with fake deps (26 factories).
- N18 promotion stub check: N21 sees the revised N15 payload and artifact id.
- Stub-node scenario runs (`compose_campaign_graph(stubs)`): happy path,
  revised + rerender, text-only, strategy awaiting, resume at N13 / N25, N01
  blocked, N03 / N09 exceptions, N16 blocked twice, N17 blocked after revision,
  N18 strategy change, rerender failing QA, N24 `no_changes` -- all route as
  designed; N06 runs exactly once on every route.
- `docker compose restart worker scheduler`: both boot, tasks module imported,
  dispatcher runs; backend reloads and health check returns 200.
- Not verified live: no campaign country generations or workflow runs exist in
  the local DB yet, so no end-to-end run, resume or approval->outbox flow was
  executed. Use `scripts/run_campaign_pipeline.py` once test campaigns exist.

## Limitations / handoffs

- Operator script: `--campaign-id` accepts the source or child campaign and
  calls `ensure_generations` for the country (seeded campaigns have target
  countries but no generation rows until "generate" is pressed).
- If a worker crashes mid-run, the run lease (`CAMPAIGN_WORKFLOW_LEASE_SECONDS`,
  default 3600 s) outlives the outbox retry backoff (~150 s total), so retries
  report `run_leased` until the lease expires. Not fixed.

- The Mermaid draws dotted N22/N25 -> J01 edges: a LangGraph drawing artifact
  of the deferred join; runtime verified above.
- N07 returns `_compact_output` in state, not the persisted payload (node
  contract mismatch, mine to fix later); resumed runs hydrate the full payload.
- All nodes share one SQLModel `Session`; a node that runs DB work in a thread
  concurrently with a parallel branch would be unsafe.
- `creative` N18 docstring still says `merge_node_maps` rejects overwrites; it
  no longer does (harmless).
- Legacy `nodes/localize_campaign.py`, `nodes/localize_shorts.py` and
  `services.py` are now unused.
- Final review UI: approvals now resume runs via the outbox (<= 1 min latency
  through the scheduled dispatcher).
