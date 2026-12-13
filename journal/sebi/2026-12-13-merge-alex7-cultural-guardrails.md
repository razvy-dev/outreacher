# Merge alex7 (cultural risk + calendar fit guardrails) into sebi7

Contributor: sebi. Task: merge `origin/alex7` (commit 1436a01) into `sebi7`, keeping both sides.

## Conflict and resolution

Alex wired the guardrails into the legacy two-node graph (`localize_campaign` / `localize_shorts`,
`_CampaignGenerationServices`, old `generate_internationalized_country(campaign_id, country_code)`).
sebi7 replaced that flow with the composed N01-N26 run pipeline (outbox jobs, per-Short runs, gates),
so the legacy nodes are no longer in `graph.py`. Resolution: keep the sebi7 run pipeline and port the
guardrails into it (no `graph.py` edit).

- `tasks/campaign_internationalization.py`: kept sebi7 flow; kept Alex's loader additions (ICP audience,
  campaign dates, brand prohibited terms) and ported his assessments as `_assess_campaign_guardrails` /
  `_assess_short_cultural_risk`.
  - Before a run executes (`_pre_run_guardrails`): source copy + calendar + focus Short transcript are
    assessed and saved on the **same run** as `localize_campaign_guardrails` and
    `localize_short_guardrails:<short id>` artifacts (the node ids Alex's service/UI read), and seeded into
    `node_outputs`.
  - After a run produces copy (`_post_run_guardrails`, also after resume): re-assessed with the localized
    draft and saved again (newest artifact wins in the UI). A blocked result marks the Short FAILED with
    `cultural_risk_blocked`, matching Alex's error code.
- New `creative/guardrail_inputs.py`: reads those artifacts from state.
  - N14 and N18 copy generation get `cultural_guardrails` context (prohibitions + calendar notes).
  - N17 and the N18 re-evaluation pass `cultural_risk_status`, `calendar_fit_status`, `cultural_prohibitions`
    into `EvaluationDraftInput`, which activates Alex's `evaluate_draft` checks (prohibition match ->
    critical issue; blocked / review_required escalation).
- `persistence.py`, `generation_schemas.py`, `service.py`: union of both sides (Alex's `overridden`
  decision and guardrail gates kept).
- Frontend `src/lib/api/generated/*`: regenerated with openapi-ts from the merged backend schema.

## Checks

- `import app.main` OK; ruff check/format clean on touched files; mypy reports no errors in touched files.
- `tsc --noEmit` (frontend) clean.
- `eval_cultural_calendar_guardrails.py --dry-run`, `check_creative_facts.py`,
  `check_minimal_change_routing.py`, `check_render_review_contract.py --dry-run`,
  `check_voiceover_gate.py --dry-run`, `check_n03_speech_kinds.py --dry-run`: all pass.
- No live end-to-end run of the guardrails inside the pipeline yet.

## Limitations / handoffs

- Legacy `nodes/localize_campaign.py` / `localize_shorts.py` keep Alex's changes but are not in the graph.
- N14 sees the guardrails as an extra context key; the copy prompt files do not mention it yet (would need
  a new prompt version).
- Guardrail approvals (`cultural_guardrail` / `calendar_guardrail`) are recorded but do not resume a run.
- Guardrail assessment failures only log a warning (pre-check: run continues without guardrails;
  post-check: Short not blocked); they never strand a Short or abort sibling Shorts.
- The campaign-level assessment now runs per Short run (before + after), not once per country.
- If N17 is `blocked` only by guardrail status and N18 returns `not_needed`, `route_after_n18` can still
  render; the post-run check then marks the Short FAILED (`cultural_risk_blocked`) but the rendered asset
  stays attached. Topology change left to Razvan.
- Raise to Razvan: guardrail artifacts are written by the Taskiq task on the run, not by a graph node.
