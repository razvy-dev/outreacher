# 2026-12-13 — Prompt 5: per-scene visual evidence, immutable campaign inputs, voiceover timing (T12/T13/T30/T31/T33)

Contributor: alex. Scope: N02/N03/N04 media-analysis contract, N14/N15/N17/N18 creative
nodes and services, N20 alignment gate, prompt versions, acceptance fixtures.
`graph.py` was not edited; integration wiring remains with Razvan.

## What changed and why

- **Visual scene-evidence contract** (`media_analysis/contracts.py`): new
  `WireVisualSceneObservation` / `VisualSceneObservation` /
  `VisibleProductObservation` / `VisualSceneCoverage` /
  `NormalizedVisualScenes` plus `indexed_scene_candidates()` and
  `normalize_visual_scene_observations()`. The wire contract is observable-only
  (actions, visible products/demos, salient context, confidence, missing
  reason); emotional/persuasive inference stays out and belongs to N04.
  Unmappable/empty/duplicate observations are dropped, never invented; every
  N02 scene gets a coverage row (`observed` / `low_confidence` / `missing`).
- **N03** (`transcribe_and_ocr_node.py`): persists
  `visual_scene_observations`, `visual_scene_coverage`,
  `visual_evidence_summary`, scene candidates in provider context; prompt
  `transcribe_and_ocr/v1.1.md`.
- **N04** (`analyze_source_strategy_node.py`, `source_strategy_service.py`):
  scene candidates now carry a `visual` block (evidence id, status, confidence,
  observation details or explicit missing reason); `evidence_catalog` emits
  `visual_scene` entries so `vis-*` ids are resolvable downstream; coverage
  gaps surface as warnings, never as invented descriptions. Prompt
  `analyze_source_strategy/v1.1.md`.
- **Creative inputs** (`creative/inputs.py`): `SourceText` carries visual
  observations/coverage (older N03 payloads degrade to explicit `missing`
  coverage per scene). New `CampaignCreativeContext` reader consumes Prompt 1's
  immutable audience/offer/approved-claims/proof/brand-examples/placement
  shapes where present and records `unknowns` instead of upgrading retrieval
  data into approvals. `claim_ids`/`claim_qualifiers` properties expose only
  approval-backed claims. New shared `offer_text()` formats dict offer facts
  into stable boundary text. `voiceover_budget_for()` derives the speech budget
  from the planned output duration and target language.
- **N14** (`copy_service.py`, `draft_localized_copy_node.py`,
  `draft_localized_copy.py`): copy context now carries `claim_qualifiers`,
  `offer_boundaries`, immutable `approved_claim_ids`; extra context embeds
  immutable campaign context, visual scene observations and the voiceover
  budget. `meaning_preserved()` is a bounded translation-tolerant heuristic
  (exact numbers/URLs must survive; word overlap for the rest). New
  `_revalidate_copy_surfaces()` rechecks qualifiers, offer boundaries,
  disclaimers and prohibited patterns across **all** persisted surfaces —
  headline/body/CTA/disclaimers plus `on_screen_hook`, `caption_lines`,
  `short_title` and the final shortened voiceover. `fit_voiceover()` now reports
  `within_budget=False` when the final script is empty. Copy payload persists
  `immutable_campaign_context`, `voiceover_budget`, `voiceover_estimated_ms`.
  Prompts `draft_localized_copy/v1.2.md`, `revise_draft_once/v1.2.md`;
  `_PROMPT_VERSIONS` updated in `creative/llm.py`.
- **N15** (`edit_service.py`, `plan_video_edit_node.py`): prompt context
  includes per-scene visual evidence/coverage, `visual_evidence_coverage`,
  immutable campaign context, and `vis-*` evidence ids join the allowed set.
  Rationale text that depends on visual content for `missing`/`low_confidence`
  scenes produces explicit warnings. Prompt `plan_video_edit/v1.2.md`.
- **N17** (`evaluation_service.py`, `evaluate_draft_node.py`,
  `nodes/evaluate_draft.py`): `EvaluationDraftInput` extended with
  hook/captions/title/voiceover surfaces, claim qualifiers, offer boundaries,
  unresolved claims, visual scene evidence and voiceover budget fields.
  Deterministic issues added/extended: `claim_qualifier_missing`,
  `offer_boundary_missing`, `unresolved_claim_asserted`,
  `localized_voiceover_missing`, `voiceover_duration_unresolved`,
  `visual_evidence_missing` (warning when copy cites visual evidence but no
  scene is observed). `_copy_text` covers all surfaces. Prompt
  `evaluate_draft/v1.2.md`.
- **N20** (`media_render/align_node.py`): `voiceover_too_long` and
  `voiceover_duration_unresolved` are critical issues that block the node;
  the voiceover is dropped from the plan rather than silently falling back —
  status becomes `blocked`, never a successful localization. N19 synthesized
  duration is checked through the existing `fit_voiceover` path.
- **Smoke/acceptance** (`backend/scripts/smoke_creative_nodes.py`): five
  sanitized acceptance fixtures (silent product demo, spoken ad with OCR,
  missing/low-confidence visual evidence, short video + long target-language
  script, qualified claim), `--acceptance`, `--export-artifacts` and
  `--compare-artifacts` modes for baseline/candidate comparison;
  `smoke_media_render.py --voiceover-fit-check` covers the N20 path.

## Architectural decisions raised to Razvan

- Shared media contract extended in place (new optional wire/persisted fields,
  backward compatible): observable-only scene evidence with per-scene coverage
  rows. Status: implemented; needs Razvan sign-off per the coordination rule.
- `CampaignCreativeContext` is a best-effort reader for Prompt 1's immutable
  brief shapes (`immutable_campaign_context` / `campaign_brief` /
  `frozen_campaign_brief` markers); it never promotes retrieval results into
  approved claims and records `unknowns` when the contract is absent. Status:
  pending Prompt 1 merge — reader accepts the agreed field names.
- Voiceover-over-budget is now a hard deterministic failure (N14 estimate +
  N17 `voiceover_duration_unresolved` + N20 `voiceover_too_long`), with no
  silent source-language fallback reported as success. Status: implemented.

## Checks run

- Earlier in this work: `smoke_media_analysis.py --dry-run` passed; creative
  smoke dry-run was iterated to green before the final surface-revalidation
  pass. Per instruction, **no validation was run after the last edits** —
  `uv run bash scripts/lint.sh`, mypy/ty/ruff and the acceptance fixtures are
  pending.

## Known limitations / handoffs

- `meaning_preserved` is a heuristic, not semantic equivalence; N17's model
  rubric remains the semantic check. Threshold may need tuning on real output.
- `CampaignCreativeContext` field names are guesses at Prompt 1's contract;
  reconcile when that branch merges.
- N20 blocks on voiceover-too-long but graph-level gating (whether a blocked
  N20 stops N21) is Razvan's wiring decision.
- Live MP4 inspection (full decode, frames, captions) requires provider/media
  prerequisites; only dry-run contract paths were exercised.
- Unrelated working-tree changes (alembic env, research module, razvan journal
  files) were preserved untouched. No commits made.
