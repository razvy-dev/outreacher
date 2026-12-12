# Creative graph nodes N04, N14, N15, N17, N18

- Contributor: razvan
- Task: wrap Alex's pure N04/N14/N15/N17/N18 functions as `CampaignGraphDeps` graph nodes (roadmap rows N04, N14, N15, N17, N18).

## What changed and why

New package `backend/app/infrastructure/workflows/campaign_generation/creative/`:

| Node | Factory | Persisted payload keys |
|---|---|---|
| N04 | `build_analyze_source_strategy_graph_node` | `status, source_strategy` (Alex `SourceStrategyAnalysis`), `evidence_catalog, input_coverage, source_language_code, detected_spoken_language, performance_note, warnings` |
| N14 | `build_draft_localized_copy_graph_node` | `status` (valid/review_required/blocked), `revision, previous_copy_artifact_id, strategy_id, strategy_hash, target_language_code, target_language_name, copy` (Alex `LocalizedCopyDraft`), `headline, primary_text, call_to_action, on_screen_hook, caption_lines, voiceover_text` (top-level, read by N19), `rationale, claim_refs, evidence_ids, issues, strategy_change_required, strategy_change_reason, legacy_campaign_draft, legacy_short_draft, warnings` |
| N15 | `build_plan_video_edit_graph_node` | `status, revision, previous_edit_artifact_id, strategy_id, copy_artifact_id, edit_decision_list` (shared `EditDecisionList`), `video_edit_plan` (Alex `VideoEditPlan`), `plan_validation, self_check, non_translation_changes, rationale, safe_zone, safe_zone_source, placement_status, warnings` |
| N17 | `build_evaluate_draft_graph_node` | `status, overall_status, evaluation` (gated `DraftEvaluation`), `provider_evaluation` (raw), `rubric_scores, rubric_total_known, rubric_max_known, unknown_dimensions, actionable_issues, needs_revision, strategy_change_required, evaluated_copy_artifact_id, evaluated_edit_artifact_id, preflight_status, performance_note` |
| N18 | `build_revise_draft_once_graph_node` | `status` (not_needed / revised / blocked / revision_limit_reached / strategy_change_required / unavailable), `revision_count, revision` (Alex `RevisionResult`: both versions + dispositions), `revised_copy, revised_copy_artifact_id, revised_edit, revised_edit_artifact_id, revised_rubric_scores, revised_overall_status, remaining_actionable_issues, issues_fixed, issues_unresolved` |

Unavailable artifacts: `{"status": "unavailable", "reason", "message"}` (e.g. `strategy_not_ready`, `source_media_unavailable`, `localized_copy_not_ready`, `no_source_short`, `creative_ai_rate_limit`). Exceptions -> `fail_attempt` on the attempt, then a fresh attempt saves the unavailable artifact. Attempts store prompt id `campaign_generation.nXX.<capability>@v1.0`, prompt hash, model, usage.

Design:
- Provider-facing response models (`creative/llm.py`, `extra="ignore"`) never ask the model for UUIDs, hashes, asset ids, output timings or coordinates; code fills them and then validates Alex's strict models. The JSON Schema is appended to the user message because the Gemini adapter does not send `response_model` to the API.
- N15: the model returns an edit brief (scene order, in-scene trims, target-language caption text, mute intent, end-card scene/text); `creative/edl.py` deterministically builds Alex's `VideoEditPlan` (contiguous timeline, clamped ranges), runs `validate_edit_plan`, converts to `EditDecisionList` (`mask_crop`->`crop`, appended end card -> `operation="end_card"` with CTA `overlay_text`/`overlay_box`, `audio_action` keep/mute, never unknown, `placement_rule_version` = N11 `rule_set_version`), round-trips JSON and runs an N16-mirroring self-check. Safe zone: N11 verified `constraints[*].safe_zone` (largest) or conservative 9:16 `x 0.08-0.92, y 0.15-0.78`. Captions are placed over the OCR box of burned-in source text when it fits the zone, else in the lower band. End-card source frames are de-duplicated from the sequence. A local end card is always present (non-translation change guaranteed); reorder is detected deterministically.
- N17 uses Alex's `evaluate_draft` gates on top of the provider rubric. `needs_revision` = rubric score <2 with fixes, or critical/warning issues with fixes (excluding `unverified_placement`); unknown scores are not passes but are not "revisable". Provider issues about placement/preflight/fonts/rights are downgraded to `info` (those gates are deterministic in N16 / Alex's evaluator).
- N18 does its own orchestration with Alex's building blocks (`draft_localized_copy`, `plan_video_edit`, `evaluate_draft`, `RevisionResult`/`RevisionIssue`) instead of calling `revise_draft_once`, which would re-evaluate the original (extra LLM call, double-counted deterministic issues). One revision; re-evaluates the revision itself. Revised copy/EDL are saved as new `N14`/`N15` artifact versions and returned as `node_outputs["N14"/"N15"]` + `workflow_artifact_ids` (works because `merge_node_maps` is now newest-write-wins) and embedded in the N18 payload. `inputs.latest_copy_payload` / `latest_edit_payload` read revisions from N18 if the reducer changes again.

Prompts: `backend/app/infrastructure/ai/prompts/campaign_generation/{analyze_source_strategy,draft_localized_copy,plan_video_edit,evaluate_draft,revise_draft_once}/v1.0.md`. All task instructions live in the prompt files (`## Task`); code only adds the target language, the input JSON and the response JSON Schema. The v1.0 files were edited during this session before any persisted run (task text moved in, readiness-issue constraint added).

Deterministic additions on top of Alex's validation:
- N14 `mixed_script_word` warning (a word mixing alphabets, e.g. a live run produced "Руמния" with a Hebrew letter); it is forwarded to N17 as a critical upstream issue so N18 fixes it.
- N18 returns `strategy_change_required` when the model says so OR when the revision drops a multi-digit approved-offer number (price/date) that the original copy kept.
- N18 dispositions: original issues fixed/unresolved/accepted_warning by code, rubric dims <2 fixed if the score improved, and every new critical/warning issue from the re-evaluation is recorded as `unresolved`. The re-evaluation receives `previous_issue_codes` so the model reuses codes.

Alex's files: no changes.

## Files touched
- `backend/app/infrastructure/workflows/campaign_generation/creative/` (new: `__init__, llm, support, inputs, edl, source_strategy_service, copy_service, edit_service, evaluation_service, revision_service, analyze_source_strategy_node, draft_localized_copy_node, plan_video_edit_node, evaluate_draft_node, revise_draft_once_node`)
- the five prompt files above
- `backend/scripts/smoke_creative_nodes.py` (new)

## Architecture decisions raised to Razvan (integrator)
1. N18 overwrites `node_outputs["N14"/"N15"]`; requires the newest-write-wins reducer (current `state.py`). Graph wiring: N04 -> ... -> N14 -> N15 -> (N16) -> N17 -> N18; N18 already re-evaluates, so re-running N17 after N18 is optional; a re-run N18 returns `revision_limit_reached` (detected via N14 `revision`).
2. N01 `node_outputs` is a summary (no rights attestations); copy/objective/product context/target language come from `generation_input`. N16 needs `rights_attestations` in N01 output.
3. N16 always blocks caption/overlay scenes (no font/text-measurement service) and blocks unverified N11 placement; N15 reports these under `self_check.expected_n16_blockers` and does not work around them.
4. No structured approved-claim ids or mandatory disclaimers in the snapshot yet: `ApprovedCopyContext.approved_claim_ids` / `mandatory_disclaimers` are empty; N12 `proof` is passed as context only.
5. Budget reservation (`reserve_budget`/`settle_budget`) is not used by these nodes yet. Revision usage appears twice in attempt rows: on the revised N14/N15 attempts and in N18's summed usage; do not sum attempt rows for budget accounting.
6. N21 compatibility (read `media_render/compiler.py` / `captions.py`): the compiler supports keep/trim/reorder/overlay/caption/end_card and `mute`, renders `end_card` `overlay_text` (falls back to `approved_cta`), rejects `end_card_asset_id` (left null by N15) and `mask`/`crop` (never emitted). `read_edit_decision_list` reads `node_outputs["N15"]`, which N18 overwrites with the revision. Captions above 20 chars/s produce a `reading_speed_too_fast` warning in alignment.

## Checks
- `ruff check`, `ruff format --check`, `mypy` on `creative/` and the smoke script: clean. `ty check`: 2 warnings (redundant cast/condition), no errors.
- `uv run python scripts/smoke_creative_nodes.py` (fake AI, in-memory persistence): all 5 nodes ok, EDL valid, N14x2/N15x2 artifact versions with `--force-revision`.
- Live: the configured model `gemini-3.5-flash` is blocked today (free-tier 20 requests/day quota exhausted, HTTP 429), so live runs used `--live --model gemini-3.5-flash-lite`. Four live runs; the last one (after all fixes except the mixed-script check):
  - N04: 7 evidence-linked observations (hook tr-1/ocr-1, conversion mechanism copy/ocr-3, ...), supplied/inferred labels.
  - N14: valid; headline "Най-якото лятно парти е само на една граница от теб: Beach, Please! 2027 на плажа в Костинещан!", CTA "Вземи Early Bird билет за 549 RON (~110 EUR) до 31 януари на beachplease.ro", 4 caption lines; legacy drafts validate.
  - N15: EDL 6 scenes (5 caption + end_card), opens on scene-2 instead of the logo card, self-check passed; expected N16 blockers listed.
  - N17: real issues found (headline typo "Костинещан", caption "Не ведем на плажа!"), cultural_fit/objective_alignment/persuasive_clarity 1/2, needs_revision=true.
  - N18: revised (no injection needed); fixed=5 unresolved=0, all 7 dims 2/2 on re-evaluation, typos corrected, N14/N15 written as revision=1 versions.
  - ~23.7k input / 6.2k output tokens, 7 provider calls, ~17 s.
  - An earlier run used `--force-revision` (injects one actionable issue into the N17 state copy) to exercise N18 when N17 passed.

## Known limitations / follow-ups
- Flash-lite output quality: one run put "руското крайбрежие" (Russian coast) in a caption line and the evaluator did not flag it; another produced "Руמния" (now caught by `mixed_script_word`) and an EDL caption typo ("завърща") that the model wrote itself instead of copying a caption line. There is no deterministic fact/spelling check; captions in the EDL are not forced to equal N14 caption lines.
- Alex's `_needs_revision` semantics (any score <2) are not used; N17 uses the narrower actionable rule above.
- Original audio is kept with localized captions; voiceover replacement is N19/N20.
- Re-run the live smoke with `gemini-3.5-flash` once its quota resets.
