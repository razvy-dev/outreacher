# Minimal-change localization: plan for the files outside the "Noduri de implementat" session

Date: 2026-12-13. Branch: `sebi7`. Planner: Fable. Status: ready to hand to implementers.

All paths are relative to `backend/app/infrastructure/workflows/campaign_generation/` unless they start with `backend/`, `frontend/` or `docs/`.

## 0. Scope and ownership

Another session ("Noduri de implementat") is still editing the working tree. Its files are **in flight** and are not assigned to any package here:

| Their agent | Files (do not touch) |
|---|---|
| done | `creative/fact_checks.py`, `creative/evaluation_service.py`, `creative/evaluate_draft_node.py`, prompt `evaluate_draft/v1.2.md`, `backend/scripts/check_creative_facts.py` |
| B (in progress) | all of `creative/*` (`minimal_edit.py`, `edl.py`, `edit_service.py`, `copy_service.py`, `timing.py`, `edit_rules.py`, `llm.py`, `inputs.py`, `revise_draft_once_node.py`, `draft_localized_copy_node.py`), prompts `plan_video_edit/*`, `draft_localized_copy/*`, `revise_draft_once/*`, `backend/scripts/smoke_creative_nodes.py` |
| D (in progress) | `media_render/replacements.py`, `font_metrics.py`, `compiler.py`, `render_service.py`, `resolve_node.py`, `align_node.py`, `media_validation.py`, `artifacts.py`, `backend/scripts/smoke_media_render.py`, `backend/scripts/fixtures/edl-reel01-*.json` |
| A (in progress) | `research/*`, `nodes/evidence_services.py`, `research_service_adapter.py`, `modules/research/*` |

Ours: `topology.py`, `graph.py`, `state.py`, `media_render/voiceover_node.py`, `nodes/generate_voiceover.py`, `media_analysis/*` (N03 and N23 nodes, `contracts.py`), prompts `transcribe_and_ocr/*` and `review_render_semantically/*`, N25/N26 nodes, `backend/scripts/smoke_media_analysis.py`, new check scripts, the frontend review UI.

Section 3 holds the contracts to hand to the other session. Section 6 is the joint checklist to run after both sessions finish.

## 1. Decisions

| # | Decision | Reason |
|---|---|---|
| D1 | **Default is KEEP.** A run where nothing country-specific is found produces the untouched source (passthrough re-mux) plus localized ad copy. This is a normal, successful outcome, not a degraded one. | Binding product rule: change the video rarely. |
| D2 | **Speech kind is produced by N03 (Gemini, which hears the audio), per segment**, as `speech_kind` = `direct_address` / `dialogue` / `singing` / `unknown`. Agent B stops inferring it by regex over the transcript. | The current inference (`creative/minimal_edit.py:111-156`) decides from English keywords and one global flag. A song whose lyrics contain "buy" or "tickets" becomes "direct address" and gets a voiceover over the music. Only the model that hears the audio can tell singing from speech. |
| D3 | **Sung lyrics never leave N03 as speech.** Singing segments stay in `speech_segments` (tagged) for evidence, but are removed from the legacy `transcript` list, and `speech_present` is recomputed as "at least one non-singing segment". | Every consumer that does not know about kinds (N04, N14 context, N17) reads `transcript`/`speech_present`. Removing lyrics there makes "never translate a song" hold by construction. |
| D4 | **`unknown` is treated as "do not touch".** `unknown` + `music_present=true` is handled as singing. `unknown` without music may fall back to B's inference. Old persisted N03 payloads have no `speech_kind` and read as `unknown`. | When in doubt, keep the original. |
| D5 | **Voiceover (N19) runs only when all hold:** at least one `direct_address` segment in a language other than the target, **no `singing` segment anywhere in the source**, N14 produced a non-empty script, and N15's audio plan says `voiceover_required=true`. `dialogue` alone never triggers a voiceover. | "Only when a translation of speech is needed; on music there is no voice to add." Mixing TTS over a clip that also contains a performance damages the performance, so mixed clips go to the human reviewer instead. |
| D6 | **N19 is gated twice:** topology routes around it (N17/N18 go straight to N20), and the node itself returns `status="skipped"` without contacting any TTS provider if it is reached anyway. | Routing keeps the run clean (no N19 artifact, no "unavailable" warning). The in-node gate protects smoke scripts and any future route. |
| D7 | **No subtitles for untranslated speech in this iteration.** Source-language `dialogue` is kept as is and reported to the reviewer. Translated subtitles are the planned fallback when a required voiceover cannot be produced, but they need two changes in the other session's files (contract C6), so they are a follow-up. | Burned-in subtitles are new on-screen content, i.e. a change. Without per-segment translations from N14 there is nothing correct to burn in. |
| D8 | **End card: default none. Agent B removed it from the minimal-change path entirely; that is accepted as the shipped default. The narrow benefit-gated rule in C5 is the follow-up for them to adopt.** Add only under the exact criteria in C5 (mandatory target-market legal notice missing from the source, or the approved CTA cannot be localized in place and no voiceover carries it), and never when the source contains singing, never when it would exceed the verified maximum duration. | The v1.2 removal is right as a default: for paid social the CTA lives in the ad copy and the platform button, and an appended card changes length and ending. A benefit-gated exception covers the two cases where the country-specific element would otherwise be absent from the video. |
| D9 | **Passthrough keeps N20 and N21.** N21 still produces the final artifact (the other session's compiler re-muxes the source without re-encoding). No new "final artifact" node. | `persistence.py:438` (`expected_nodes = {"N21","N24"}`), N25 (`source_nodes=("N24","N21")`), the export service (`FINAL_OUTPUT_NODES`) and `resume.py` all key on an N21/N24 artifact. Reusing N21 means zero changes to gates, resume, export and DB. |
| D9b | **`no_change` does not skip N20-N22.** The coordinator's alternative (jump from N18 to N25) was rejected. | It would leave no final-output artifact for the N25 gate and N26 export, and would need changes in `persistence.py`, `resume.py`, the export service and a new artifact writer. N20 and N21 cost one font-metrics load and one stream copy; N22 confirms the file decodes. |
| D10 | **A no-change render skips N23 and N24:** N22 runs, then N25. | There is nothing to review against a plan and nothing to fix. N23 would cost a Gemini call and report the kept source language as "leakage". |
| D11 | **N23 becomes minimal-change aware and stays advisory.** New prompt v1.1 receives the list of intended changes and intentionally kept elements. Kept singing, lyrics, names, logos and untouched audio are not leakage. A difference from the source that is not in the plan is reported as `unjustified_change`. N23 issues can trigger one deterministic fix (replacement cover) but can never end a run. | v1.0 tells the reviewer that any remaining source language is a critical defect, which contradicts the product rule. |
| D12 | **No DB migration, no new state keys.** Routing reads `node_outputs` only. All new fields are additive JSON in artifact payloads. | Payloads are schemaless JSON columns; resume hydrates `node_outputs` from artifacts, so routing predicates work after a resume without extra state. |
| D13 | **VideoGen is not planned.** The future hook is the single function `voice_mode(state)` in the new `render_gates.py` (returns `"none"` or `"tts_mix"` today; a later `"dub_video"` value would route N17/N18 to a dub node instead of N19, and that node would hand N21 a replacement audio/video asset). | Postponed by the user; one named seam is enough. |

| D14 | **N03 v1.1 asks Gemini for native `box_2d` boxes** (`[ymin, xmin, ymax, xmax]`, integers 0-1000) and for visibility windows that include fade-in and fade-out. Code converts to the existing normalized `x, y, width, height`; the persisted payload shape does not change. | Measured on Reel 01 by the other session: free-form coordinates come back about 0.07 too low in y and windows are 0.3-0.6 s too tight. `box_2d` is the format the model is trained to emit. Agent D's frame-based snap stays as the second line of defence. |

## 2. Current state

### 2.1 What the uncommitted work already does (read in the working tree)

- `creative/minimal_edit.py`: one full-length `keep` scene (`source-full`, L353-360), `end_card_cta=None` (L427), in-place `TextReplacement`s only for decisions with text and a box (L339), `no_change = not usable and not audio.voiceover_required` (L421). Strategy-conflicting text is kept and flagged, never cut (L288-295).
- `creative/edit_service.py`: N15 payload carries `status` (`no_change` when applicable, L341-342) and `edit_rules = {mode: "minimal_change", no_change, audio_plan, on_screen_decisions, text_replacements, strategy_conflicts, ...}` (L312-321, L389).
- `creative/copy_service.py`: N14 payload carries `voiceover_required` (L538), `audio_plan` (L541), and `voiceover_text` is `None` when no voiceover is needed (L525-529).
- `artifacts.py`: `TextReplacement` and `EditScene.text_replacements` (L74-124).
- `media_render/compiler.py`: `_passthrough` re-muxes with `-c copy` when the EDL covers the full source, has no cues and no replacements, and the streams are copy-safe (L309-321, L505-544). `decide_scene_audio` keeps source audio when no scene requests narration (L195-214).
- `media_render/align_node.py`: drops the voiceover when no scene requests narration and labels the plan "No voiceover requested".
- `creative/edl.py` `self_check`: the "no non-translation change" failure is removed.
- `plan_video_edit/v1.2.md`: in-place text localization only; no demand for extra changes.
- `evaluate_draft/v1.2.md` + `fact_checks.py`: unjustified cut/reorder/audio change over music is critical.

### 2.2 Gaps and bugs in files we own

| # | Where | Problem |
|---|---|---|
| G1 | `topology.py:263`, `:278`, `:370-372` | N19 is mandatory for every video run. There is no branch for "no voiceover needed" or "nothing changed". |
| G2 | `media_render/voiceover_node.py:111-129` | `_approved_script` falls back to the legacy `short.saved_draft.voiceover_text` when N14/N18 carry no script. With N14 now emitting `voiceover_text=None` on purpose, a stale legacy draft can still be voiced over music. |
| G3 | `media_render/voiceover_node.py:197-203`, `:243-256` | When no voice is needed the node reports `unavailable: no_approved_script` or `tts_not_configured`. This does **not** end the run (`media_render/common.py:113-122` turns `NodeUnavailable` into a stored `unavailable` artifact, no `stage_errors`), but it writes a misleading warning and artifact on every music-only run. |
| G4 | `media_render/voiceover_node.py` (whole) | No check of speech kind or singing; `input_node_ids=("N14","N18","N15")` (L285) omits N03. |
| G5 | prompt `transcribe_and_ocr/v1.0.md` (constraints line 3) | "Song lyrics count as speech only when clearly sung vocals are intelligible" sends intelligible lyrics into `speech_segments` with no marker. |
| G6 | `media_analysis/contracts.py:30-36`, `:59-70` | No speech-kind field on the wire or persisted segment. `music_present` is the only music signal and nothing derives from it. |
| G7 | `media_analysis/contracts.py:157-187` | The legacy `transcript` list is built from all segments, lyrics included; `speech_present` is copied from the model. |
| G8 | prompt `review_render_semantically/v1.0.md` | `source_language_leakage` is defined as any remaining source-language speech or text and rated critical ("wrong language for the market"). Under minimal change this flags every kept song, lyric line and untranslated dialogue. |
| G9 | `media_analysis/review_render_semantically_node.py:150-170` | The review context has no list of intended changes, no speech kinds, no "kept on purpose" list, so the reviewer cannot tell a planned keep from a defect or spot an unplanned change. |
| G10 | `media_analysis/review_render_semantically_node.py:69-74` | `_bounded_json` returns a cut-off string when the payload exceeds 24,000 characters, so the context contains broken JSON. The N15 payload with per-item decisions will exceed this. |
| G11 | `media_analysis/contracts.py:230-240` vs `media_render/resolve_node.py:135-140` | **Existing integration bug.** N23 stores issues as `{time_ms, end_ms, severity critical/major/minor, category, confidence float, ...}`. N24 validates each one as `SemanticReviewIssue` (`nodes/review_render_semantically.py:35-45`: `code`, severity `critical/warning/info`, `frame_timestamp_ms`, confidence as a word, `extra="forbid"`). Every N23 issue fails validation and is dropped with "did not match the review schema; ignored". The replacement-cover fix in N24 (`REPLACEMENT_FIX_CODES`) can therefore never fire. |
| G12 | `topology.py:281-292` | A passthrough render still goes through N23 and N24. |
| G13 | `topology.py:1-27` docstring | Describes the old routes only. |
| G14 | prompt `transcribe_and_ocr/v1.0.md`, `media_analysis/contracts.py:39-47` | Boxes are requested as free-form `x, y, width, height` floats; measured error on Reel 01 is about 0.07 in y, and time windows are too tight. In-place replacement depends directly on these values. |

Passthrough outputs keep the source size and audio rate (Reel 01: 720x1280, 44.1 kHz). Checked for hard-coded 1080x1920 / 48 kHz assumptions in our files: `review_render_semantically_node.py` uses only `duration_ms`; `approval_gate.py`, `await_final_review.py`, `package_and_export.py` and `export_service.py` (`_select_video` picks by asset reference) use no dimensions. None found. WP5 must verify the frontend video preview does not force a 9:16 1080x1920 box.

`graph.py`, `state.py`, `resume.py`, `persistence.py`, `nodes/approval_gate.py`, `nodes/await_final_review.py`, `nodes/package_and_export.py` and `modules/campaign_workflow/export_service.py` were read and need **no change** under D9 and D12. A skipped N23 shows as `semantic_qa: unavailable` in the export report, which is accurate.

### 2.3 Gaps in the other session's design (report to them; not our files)

| # | Where | Problem | Proposed fix |
|---|---|---|---|
| X1 | `creative/minimal_edit.py:115-121` | One global `performance` flag marks **every** speech segment as singing when music is present and a note mentions a music word. A talking head with a music bed and the note "lyrics in English" loses its voiceover; a song with no such note is treated as speech. | Read `speech_kind` per segment (C1). |
| X2 | `creative/minimal_edit.py:81-85`, `:122-123` | `_OFFER_SPEECH` is English-only and matches common words (`order`, `shop`, `book`, `code`). Non-English direct address is never detected; lyrics with those words are. | Drop the regex when `speech_kind` is known; keep it only as the fallback for `unknown` without music. |
| X3 | `creative/minimal_edit.py:137-146` | Voiceover is required even when the same source also contains singing; `audio_action="mix_approved"` is then set on the whole full-length scene (L396-398), so TTS is mixed over the performance. | `voiceover_required=False` when any segment is singing; flag for review (D5). |
| X4 | `creative/minimal_edit.py:69` | `_PHONE` matches dates and date ranges such as `12.07.2026` or `10-14.07.2026` (digits and dots, nine or more characters), forcing a "phone" replacement. | Require a leading `+`/`00`/`0` and exclude date shapes. |
| X5 | `creative/minimal_edit.py:254-268` | A forced category (price, URL, phone, legal) always becomes a replacement, even when the localized text equals the source text (the prompt says keep URLs and numbers verbatim). The renderer then paints a cover and re-types identical text: a visible change with no benefit. | Drop the replacement when the normalized localized text equals the source text; record `keep` with reason `identical_after_localization`. Same when source language is the target. |
| X6 | `creative/minimal_edit.py:64-80` | `_CTA` and `_LEGAL` are English-only; `_URL` matches any `word.tld` pair such as `do.it`. | Prefer the model's classification for these, keep regex as a floor only. |
| X7 | `creative/minimal_edit.py:384-394` | More than 20 replacements per scene are silently cut to 20 (warning only). A video with half its text localized is worse than either extreme. | Mark the plan `review_required` and list the dropped items. |
| X8 | `creative/copy_service.py:413` | `voiceover_required` defaults to `True` when no audio plan is passed. | Default to `False` (default is KEEP). |
| X9 | `creative/edl.py` `self_check` (around L588-591) | Appends "output is longer than the verified maximum duration" and removes it a few lines later; the N16 expectation text still says text overlays are blocked until a font service exists. | Delete the dead append/remove pair; update the text. |
| X10 | `media_validation.py:713-763` (N22) | With verified placement rules, a passthrough whose aspect ratio or duration differs from the placement is a critical failure. The untouched source should not be failed for its own shape. | For a passthrough render report these two as warnings for the reviewer. Our routing (WP3) sends a no-change render to N25 whatever N22 says, so this is about the label, not about blocking. |
| X11 | `media_render/compiler.py:309-315` | When `_stream_copy_safe` is false, a no-change plan is re-encoded. The result is no longer bit-identical. | Acceptable, but set a payload field `render.reencoded_without_changes=true` so the reviewer sees it. |
| X12 | `media_render/align_node.py` (voiceover_requested) | `mute` counts as a narration request. | Count only `replace_voiceover` and `mix_approved`. |
| X13 | `media_render/resolve_node.py:135-140` | See G11. We fix it on the N23 side (WP2) by emitting the shape N24 expects, so no change is needed in `resolve_node.py`. They only need to confirm the code names in C4. |
| X14 | `creative/fact_checks.py:866-869` | Uses `music_present` plus all `speech_segments` to decide "audio change over music". | Use `speech_kind == "singing"` (C1). |
| X15 | `draft_localized_copy/v1.1.md`, `revise_draft_once/v1.1.md` | Still ask for burned-in caption lines and a voiceover script on every run. | New versions: write `voiceover_text` only when `audio_plan.voiceover_required`, translate only the listed `direct_address` segments, never lyrics. |

## 3. Contracts to hand to the other session

### C1. N03 speech kind (we produce, B reads)

Per segment, in `node_outputs["N03"]["speech_segments"][i]`:

```
"speech_kind": "direct_address" | "dialogue" | "singing" | "unknown"
```

- `direct_address`: a person or narrator speaks to the viewer (talking head, voice-over narration, presenter to camera).
- `dialogue`: people speak to each other or to someone on site (interview, skit, backstage talk), not to the viewer.
- `singing`: sung or rapped vocals, chants, crowd sing-along, and MC or artist hype shouts that are part of a music performance.
- `unknown`: the model could not decide, or the artifact predates this field.

New top-level N03 fields (derived in code, never from the model): `speech_kinds: {kind: count}`, `lyrics_present: bool` (any singing segment).

Changed semantics: `transcript` and `low_confidence_spans` contain **non-singing segments only**; `speech_present` is true only when a non-singing segment exists. `speech_segments` still contains every segment in time order, so existing `tr-N` evidence ids built from `speech_segments` do not shift.

Backward compatibility: the field is optional when reading. A missing or invalid value is `unknown`. Rule for `unknown`: with `music_present=true` treat as `singing`; otherwise B may apply its own inference.

Exact name for agent B: the field is `speech_kind` on each item of `node_outputs["N03"]["speech_segments"]`; its values map one-to-one onto B's `audio_plan.speech[].kind` (`singing`, `dialogue`, `direct_address`), plus `unknown`.

What B needs to do: in `creative/inputs.py` `read_source_text`, copy `speech_kind` into each `SourceText.speech` item; in `classify_audio`, use it as the `kind` and drop the global `performance` flag.

### C1b. N03 on-screen text boxes (we produce; shape of the persisted payload is unchanged)

Wire shape requested from Gemini in v1.1 (internal to N03):

```
on_screen_text[i] = { "text": str, "start_ms": int, "end_ms": int,
                      "box_2d": [ymin, xmin, ymax, xmax],   # integers, 0-1000, origin top-left
                      "confidence": float }
```

Persisted shape, unchanged for every reader: `on_screen_text[i] = {text, start_ms, end_ms, x, y, width, height, confidence}` with values in 0-1, where `x = xmin/1000`, `y = ymin/1000`, `width = (xmax-xmin)/1000`, `height = (ymax-ymin)/1000`. Old artifacts and old wire objects with `x, y, width, height` remain valid. New top-level field `ocr_box_format: "box_2d_1000"` (absent on old artifacts) tells agent D's snap step which prompt produced the boxes.

### C2. Voiceover and no-change signals (B produces, we read)

Our routing and N19 gate read exactly these keys. Please keep them stable, and keep them present in `revised_copy` / `revised_edit` inside the N18 payload (topology promotes those into `node_outputs["N14"]` / `["N15"]`).

| Key | Type | Meaning |
|---|---|---|
| `node_outputs["N15"]["edit_rules"]["no_change"]` | bool | No usable text replacement, no voiceover, no end card. |
| `node_outputs["N15"]["edit_rules"]["audio_plan"]["voiceover_required"]` | bool | D5 holds. |
| `node_outputs["N15"]["edit_rules"]["audio_plan"]["reason"]` | str | Shown to the reviewer. |
| `node_outputs["N14"]["voiceover_required"]` | bool | Same decision at copy time. |
| `node_outputs["N14"]["voiceover_text"]` | str or null | Null when not required. |
| `node_outputs["N15"]["status"]` | `valid` / `review_required` / `no_change` / `blocked` | Read only as a cross-check; `edit_rules.no_change` is the routing key. |

Missing keys are read as "no voiceover" and "not no-change" (we render normally and add no voice).

### C3. Render signals (D produces, we read)

`node_outputs["N21"]["render"]["passthrough"]` (bool) and `["render"]["text_replacements"]` (list with `scene_index`, `replacement_index`, `start_ms`, `end_ms`, `text`, `source_text`). N23 uses the list as the "intended changes" context.

### C4. N23 issue shape (we produce, D's N24 reads)

`node_outputs["N23"]["issues"]` items will match `SemanticReviewIssue` exactly: `{code, severity: critical|warning|info, description, confidence: high|medium|low|unknown, frame_timestamp_ms, scene_index: null, evidence, recommended_action}`. Codes we emit:

| N23 category | `code` | Max severity sent to N24 |
|---|---|---|
| `replacement_defect` (source text visible under or beside a cover, cover mismatch) | `source_text_visible` (already in `REPLACEMENT_FIX_CODES`) | warning |
| `caption_error` | `caption_error` | warning |
| `unjustified_change` | `unjustified_change` | warning |
| `source_language_leakage` | `source_language_leakage` | warning |
| `claim_mismatch`, `brand`, `cultural`, `visual`, `audio` | same as category | warning |

Nothing from N23 is sent as `critical`, so N24 never returns `blocked` because of the advisory reviewer. The full-fidelity list (original severity, float confidence, `end_ms`, category) is kept under `node_outputs["N23"]["review_issues"]`.

### C5. End card (narrow rule for B to adopt as a follow-up)

Agent B removed the end card from the minimal-change path; an end card now exists only through an explicit strategy requirement in the old planner. That is acceptable to ship. The user asked for an end card "where it brings a benefit", so the rule below should be added next; until then the reviewer sees `end_card.decision = "none"` implicitly.

Field in the N15 payload:

```
"edit_rules": { "end_card": {
    "decision": "none" | "add",
    "benefit": null | "mandatory_legal_notice" | "cta_not_localizable_in_place",
    "reason": "<one sentence>",
    "text": null | "<target-language text>",
    "duration_ms": null | 2000..3000,
    "evidence_ids": []
} }
```

`decision="add"` only when **all** hold:

1. One benefit applies:
   - `mandatory_legal_notice`: the approved strategy lists a disclaimer that must appear in the video for the target market, and no on-screen item in the source (kept or replaced) carries it.
   - `cta_not_localizable_in_place`: the source shows or speaks a CTA, URL, price or phone that is specific to another country, it could not be replaced in place (no box, or the text does not fit), no voiceover is being produced, and the approved offer provides the target-market value.
2. No segment has `speech_kind == "singing"` and `lyrics_present` is false.
3. Source duration plus the card stays within the verified maximum duration (when one is verified).
4. The card text comes verbatim from the approved offer/CTA or the mandatory disclaimer, not from the model.

Otherwise `decision="none"` with the reason recorded. `no_change` must be false when `decision="add"`. `fact_checks` should raise critical for an `end_card` scene without `decision="add"` and a benefit, or with singing present. If only one of the two benefits is implemented first, implement `mandatory_legal_notice`.

### C6. Follow-up they would own (not blocking)

Subtitle fallback for D7: N14 emits `speech_translations: [{evidence_id, start_ms, end_ms, text}]` for `direct_address` segments only; N20 burns them as bottom captions **only** when `voiceover_required` is true and N19 did not succeed.

### C7. What N16, N20 and N22 must accept (D's files)

- N19 may be **absent** from `node_outputs` (routed around) or present with `{"status": "skipped", "audio_action": "keep_source_audio", "reason": "source_audio_is_music" | "not_required_by_audio_plan" | "no_script", "message": str | null}` and no `audio` key. In both cases N20 must plan with no voiceover and must not emit a "voiceover unavailable" warning. The current `align_node.py` already does this for all-`keep` plans.
- N19 `status="unavailable"` keeps its meaning: a voiceover was needed and could not be produced.
- N16 must not return `blocked` for an N15 payload with `status="no_change"`; `route_after_n16` and `route_after_n18` end the run on a blocked preflight.
- N22 must return a normal result for a passthrough render (source size and audio rate, e.g. 720x1280 at 44.1 kHz). See X10 for the placement checks.

## 4. Work packages

No test suite exists in `backend/` (no `test_*.py`, no pytest config). Verification follows the repo's existing pattern: self-checking scripts in `backend/scripts/` that exit non-zero on a failed assertion and need no DB, no network and no render.

Order: WP1, WP3 and WP5 can start at once and run in parallel. WP2 depends on WP1 (uses its `contracts.py` additions). WP4 depends on WP3 (imports `render_gates.py`). Both dependencies are on signatures written below, so WP2 and WP4 may also start in parallel if the implementers follow those signatures exactly.

```
WP1 (N03 kinds) ──► WP2 (N23)
WP3 (routing)   ──► WP4 (N19 gate)
WP5 (frontend)      independent
```

### WP1. N03 emits speech kinds; lyrics never count as speech

Goal: G5, G6, G7; contract C1.

Files owned:
- `backend/app/infrastructure/ai/prompts/campaign_generation/transcribe_and_ocr/v1.1.md` (new; v1.0 stays untouched)
- `media_analysis/contracts.py`
- `media_analysis/transcribe_and_ocr_node.py`
- `backend/scripts/smoke_media_analysis.py`
- `backend/scripts/check_n03_speech_kinds.py` (new)

Changes:
1. Prompt v1.1 (copy v1.0, same header format, new change note). Replace the lyrics constraint with: transcribe audible vocals verbatim, never translate; give every segment a `speech_kind` with the four definitions from C1; sung, rapped or chanted vocals and performance hype shouts are always `singing`, even when the words mention tickets, prices or a call to action; use `unknown` rather than guessing. Add `speech_kind` to the output schema line. State that `speech_present` means spoken (non-sung) speech.
2. `contracts.py`, N03 part:
   - `SpeechKind = Literal["direct_address", "dialogue", "singing", "unknown"]`.
   - `WireSpeechSegment.speech_kind: str = "unknown"` (loose on the wire).
   - `SpeechSegment.speech_kind: SpeechKind = "unknown"`.
   - `NormalizedTranscriptOcr` gains `speech_kinds: dict[str, int]` and `lyrics_present: bool`.
   - `normalize_transcript_ocr`: lower-case and validate the kind, anything else becomes `unknown`. Build `spans` and `low` from non-singing segments only (keep the `zip(..., strict=True)` aligned by filtering first). `speech_present = any(kind != "singing")`. Change the "Speech reported present but no valid segments" warning to fire only when the model said speech is present and there are no segments of any kind. Add the warning "Source vocals are sung; lyrics are kept in the original and never translated." when `lyrics_present`.
   - Also in this file, for WP2: add `"unjustified_change"` and `"replacement_defect"` to `IssueCategory` and `_CATEGORIES`.
   - On-screen text (C1b, G14): `WireOnScreenText` gains `box_2d: list[int] | None = None`; `x`, `y`, `width`, `height` become `float | None = None`. In `normalize_transcript_ocr`, use `box_2d` when it has four numbers with `ymax > ymin` and `xmax > xmin` (clamp each to 0-1000, divide by 1000); otherwise fall back to `x, y, width, height`; otherwise drop the item and count it. The `TextBox` output is unchanged.
   - Prompt v1.1 on-screen text section: ask for `box_2d` `[ymin, xmin, ymax, xmax]` on a 0-1000 scale, tight around the glyphs of the whole text block; `start_ms` is the first frame where any part of the text is visible and `end_ms` the last, including fade-in and fade-out.
3. `transcribe_and_ocr_node.py`: add `"ocr_box_format": "box_2d_1000"` to the payload; `PROMPT_VERSION = "1.1"`; bump `SERVICE_VERSION` to `media_analysis.transcribe_ocr.2+...`; add `speech_kinds` and `lyrics_present` to the payload.
4. `smoke_media_analysis.py`: add `speech_kind` to the offline fixture segments (one singing, one direct address) and print `speech_kinds` / `lyrics_present` in the live summary.
5. `check_n03_speech_kinds.py`: pure checks of `normalize_transcript_ocr`.

Relies on: nothing.

Acceptance:
- A wire result with two singing segments and `speech_present=true` normalizes to `transcript == []`, `speech_present is False`, `lyrics_present is True`, two items in `speech_segments`.
- A segment without `speech_kind`, or with `"SINGING "` or `"chorus"`, becomes `unknown` / `singing` / `unknown` respectively.
- An old-shape wire object (no `speech_kind`, boxes as `x, y, width, height`) still validates and yields the same `TextBox` as before.
- `box_2d = [600, 100, 680, 900]` yields `x=0.1, y=0.6, width=0.8, height=0.08`; an inverted or three-element `box_2d` with no fallback fields is dropped and counted.
- `prompts.load("campaign_generation.transcribe_and_ocr", "1.1")` works and v1.0 is byte-identical to before.

### WP2. N23 reviews against the intended changes and speaks N24's schema

Goal: G8, G9, G10, G11; decisions D11; contract C4.

Files owned:
- `backend/app/infrastructure/ai/prompts/campaign_generation/review_render_semantically/v1.1.md` (new)
- `media_analysis/review_render_semantically_node.py`
- `backend/scripts/check_render_review_contract.py` (new)

Changes:
1. Prompt v1.1. Add a "Minimal-change rule" section: the render must equal the source except for the items in `change_scope.intended_changes`. Redefine:
   - `source_language_leakage`: only where an intended change is missing (a planned replacement still shows the source text; a voiceover was expected and none is audible). Singing, lyrics (sung or displayed), names, logos, and everything in `change_scope.kept_on_purpose` are never leakage.
   - `replacement_defect` (new): original text visible under or beside a replacement cover, cover colour or position clearly off, replacement text cut off.
   - `unjustified_change` (new): anything that differs from what the plan describes, such as text not listed in `intended_changes`, an added card, a cut, a voice over music or singing, music that is ducked or replaced when `voiceover_expected` is false.
   - Severity guide: nothing about kept source-language content is critical.
2. Node:
   - `PROMPT_VERSION = "1.1"`, bump `SERVICE_VERSION`.
   - Replace `_bounded_json(plan)` with a built summary `change_scope`: `{mode, no_change, voiceover_expected, audio_reason, intended_changes: [{source_text, text, start_ms, end_ms, reason}] (from N21 render.text_replacements, else N15 edit_rules.text_replacements, cap 60), kept_on_purpose: [{source_text, reason}] (from N15 edit_rules.on_screen_decisions with action keep, cap 60), speech_kinds, lyrics_present, music_present (from N03), end_card (N15 edit_rules.end_card or null)}`. Send the localized copy as a small dict (headline, CTA, voiceover_text), not the whole payload. Delete `_bounded_json`.
   - Add `change_scope` and the N03 artifact to the input hash and `upstream_artifact_ids`.
   - Payload: `review_issues` = today's rich list; `issues` = the C4 shape built by a pure function `to_resolver_issue(issue) -> dict` (category to code per the C4 table, `major`→`warning`, `minor`→`info`, `critical`→`warning`, confidence ≥0.8 `high`, ≥0.5 `medium`, else `low`, `frame_timestamp_ms = time_ms`). Keep `issue_counts` computed from `review_issues`.
   - If reached for a no-change render (should not happen after WP3), return `save_unavailable(..., "no_change_render")` without calling Gemini.
3. `check_render_review_contract.py`: build sample `RenderReviewIssue`s for every category, run `to_resolver_issue`, validate each result with `SemanticReviewIssue.model_validate`, assert none is `critical`, assert `replacement_defect` maps to a code in `resolve_node.REPLACEMENT_FIX_CODES` (import read-only).

Relies on: WP1 (`IssueCategory` additions); C2, C3 keys (all read with `.get`, missing keys give an empty scope and the warning "change scope unavailable").

Acceptance: the check script passes; with empty N15/N21 outputs the context builder returns a valid dict; the context is always valid JSON under 24,000 characters.

### WP3. Routing: skip N19 when no voice is needed, skip N23/N24 when nothing changed

Goal: G1, G12, G13; decisions D6, D9, D10, D13.

Files owned:
- `render_gates.py` (new, next to `topology.py`; pure functions, imports only `state.py`)
- `topology.py`
- `graph.py` and `state.py` (owned to prevent conflicts; **no change expected**)
- `docs/plans/razvan/campaign-graph.mmd` (update the drawing if it is generated from `stub_nodes`)
- `backend/scripts/check_minimal_change_routing.py` (new)

`render_gates.py` signatures (WP4 depends on these):

```python
def audio_plan(state) -> dict[str, Any]          # N15.edit_rules.audio_plan, {} if absent
def source_has_singing(state) -> bool            # N03: any speech_kind == "singing", or lyrics_present,
                                                 # or (music_present and every segment kind is "unknown")
def voiceover_script(state) -> str | None        # N14.voiceover_text / voiceover_script, stripped, else None
def voiceover_needed(state) -> bool              # audio_plan.voiceover_required is True
                                                 # and N14.voiceover_required is not False
                                                 # and voiceover_script(state) is not None
                                                 # and not source_has_singing(state)
def voiceover_skip_reason(state) -> str          # "source_audio_is_music" | "not_required_by_audio_plan"
                                                 # | "no_script" (first that applies; "" when needed)
def voice_mode(state) -> Literal["none", "tts_mix"]   # future "dub_video" hook (D13)
def is_no_change(state) -> bool                  # N15.edit_rules.no_change is True and not voiceover_needed(state)
```

`topology.py` changes:
1. `route_after_n17` L263 and `route_after_n18` L278: replace `_n("N19")` with `_render_entry(state)`, which returns `_n("N19")` when `voice_mode(state) == "tts_mix"`, else `_n("N20")`.
2. Add `_n("N20")` to the target lists of the N17 and N18 conditional edges (L363-368).
3. `route_after_n22`: after the existing two checks, `return _n("N25") if is_no_change(state) else _n("N23")`. Add `_n("N25")` to the N22 edge targets (L379). The existing "second failed technical check ends the run" rule cannot apply to a no-change render because N24 never runs for it.
4. Update the module docstring: the three video shapes (full: N19→N20→N21→N22→N23→N24; no voice: N20→…; no change: N20→N21→N22→N25).
5. Do not touch: parallel groups A and B, both joins, `RECURSION_LIMIT`, `_count_revision`, `_count_rerender`, `route_entry` and the N13/N25 resume path, `NODE_NAMES`, the text-only route.

Resume note for the implementer: on resume at N25 the state is hydrated from artifacts; a skipped N19/N23/N24 simply has no artifact, and N25 falls back to the N21 artifact (`source_nodes=("N24","N21")`). Nothing to change.

`check_minimal_change_routing.py`: compile `compose_campaign_graph` with scripted fake nodes (pattern: `stub_nodes()`, each fake returns a fixed `node_outputs` entry and records its id), invoke with `recursion_limit=RECURSION_LIMIT`, and assert the visited order for the five scenarios in section 5. Also assert the pure predicates directly on dict states, including missing keys and an old N03 payload without `speech_kind`.

Relies on: C1, C2.

Acceptance:
- Music-only state: N19, N23, N24 are not visited; N20, N21, N22, N25 are.
- Text-only replacement state: N19 not visited; N23 and N24 visited.
- Direct-address state: N19 visited.
- Direct address plus singing in the same source: N19 not visited.
- Text-only campaign (no shorts) route is unchanged.
- Graph compiles; `python -c "from ...topology import compose_campaign_graph, stub_nodes; compose_campaign_graph(stub_nodes())"` succeeds.

### WP4. N19 gate

Goal: G2, G3, G4; decision D6.

Files owned:
- `media_render/voiceover_node.py`
- `nodes/generate_voiceover.py` (no change expected; owned to prevent conflicts)
- `backend/scripts/check_voiceover_gate.py` (new)

Changes in `voiceover_node.py`:
1. First statement of `body()`: if `not voiceover_needed(state)`, return `NodeResult(payload={"status": "skipped", "audio_action": "keep_source_audio", "reason": voiceover_skip_reason(state), "message": audio_plan(state).get("reason")})` with no warnings. Do this **before** `_provider_chain()` / `_provider_setup()` so no provider configuration is read.
2. `_approved_script`: remove the legacy `short_drafts` / `saved_draft` fallback (L121-129). The script comes only from N18 or N14 artifacts. Keep the N18-then-N14 order.
3. `input_node_ids=("N03", "N14", "N18", "N15")`.
4. When a voiceover **is** needed and no provider is configured, behaviour stays as today (`unavailable: tts_not_configured`), plus a warning text that names the consequence: "Direct-address speech stays in the source language; reviewer decision needed."
5. Leave `AssetKind.MUSIC` for the stored mp3 as is (no AUDIO kind exists; out of scope).

`check_voiceover_gate.py`: call the node with a fake `deps` (pattern in `smoke_media_render.py`: in-memory persistence) for (a) music-only state, (b) N14 `voiceover_text=None` with a legacy `saved_draft` present, (c) singing plus direct address. Assert `status == "skipped"` in all three, zero TTS client constructions (monkeypatch `build_tts_client` to raise), and no `"unavailable"` warning.

Relies on: WP3 `render_gates.py`; C1, C2. N20 (D's `align_node.py`) already treats any N19 status other than `succeeded` as "no voiceover", and `render_service.voiceover_asset_id` only falls back to N19 when it succeeded, so `skipped` needs no change on their side (contract C7).

Acceptance: the check script passes; with TTS settings unset and a music-only state the node writes one artifact with `status="skipped"` and no warnings.

### WP5. Review UI shows the minimal-change outcome

Goal: the human at N25 sees at a glance what changed and why, including "nothing".

Files owned:
- `frontend/src/components/campaigns/workflow/stage-timeline.tsx`
- `frontend/src/components/campaigns/workflow/workflow-ui.tsx`
- `frontend/src/components/campaigns/workflow/workflow-utils.ts`
- `frontend/src/components/campaigns/workflow/artifact-details.tsx`

Changes:
1. `stage-timeline.tsx` L218-224 currently surfaces a payload status only for N01. Extend the same mechanism to: N15 `no_change` → chip "No change needed"; N19 `skipped` → "Voiceover not required"; N21 with `render.passthrough` → "Original video (untouched)"; N03 with `lyrics_present` → "Music / singing: kept".
2. `workflow-ui.tsx`: add neutral-tone entries for `no_change` and `skipped`.
3. `artifact-details.tsx`: for an N15 artifact with `edit_rules.mode === "minimal_change"`, render a short "Changes to the video" block above the raw payload: audio decision and reason; table of `text_replacements` (source text, new text, reason); count of kept items; `strategy_conflicts` as warnings; `end_card` decision and reason when present. For `no_change`, one sentence: "The localized video is the original; only the ad copy is localized."
4. Check the video preview used at the final review: it must show a passthrough file at its own aspect ratio (Reel 01 is 720x1280) and not assume 1080x1920.
5. All fields are read defensively from the untyped payload; no generated API types change, no backend change.

Relies on: C2, C3, C5 keys (optional).

Acceptance: `pnpm lint` and `pnpm build` (or the repo's equivalents in `frontend/package.json`) pass; a run detail page with old artifacts renders exactly as before.

## 5. Verification

Per package:
- `cd backend && uv run bash scripts/lint.sh` (mypy, ty, ruff check, ruff format check on `app`).
- `cd backend && uv run python scripts/check_n03_speech_kinds.py` (WP1)
- `cd backend && uv run python scripts/check_render_review_contract.py` (WP2)
- `cd backend && uv run python scripts/check_minimal_change_routing.py` (WP3)
- `cd backend && uv run python scripts/check_voiceover_gate.py` (WP4)
- `cd backend && uv run python scripts/smoke_media_analysis.py` in its offline mode (WP1). The live mode calls Gemini; run it once on Reel 01 after WP1 to confirm the model fills `speech_kind`.
- Frontend lint and build (WP5).

No final renders are run here. `smoke_media_render.py --dry-run` belongs to the other session.

Scenarios (each is a fixed state in `check_minimal_change_routing.py`; expected nodes after N18):

| Scenario | N03 | N14 / N15 | Expected route | Expected output |
|---|---|---|---|---|
| S1 Singing artist on stage, no localizable text | `music_present`, all segments `singing` | `voiceover_required=false`, `no_change=true` | N20, N21, N22, N25 | Passthrough. N19, N23, N24 not run. |
| S1b Singing artist, source-language caption on screen | as S1 | one replacement, `no_change=false` | N20, N21, N22, N23, N24, N25 | Text replaced in place, audio copied. N19 not run. |
| S2 Talking head, direct address in source language | segments `direct_address`, language ≠ target | `voiceover_required=true`, script present | N19, N20, N21, N22, N23, N24, N25 | Voiceover mixed. With TTS unset: N19 `unavailable`, run continues, reviewer warning. |
| S3 Source already in target language | `direct_address`, language = target | `voiceover_required=false`, `no_change=true` | as S1 | Passthrough. |
| S4 Price / URL text only | no speech or music only | replacements with reason `price_currency` / `url`, no voiceover | as S1b | Text replacement only. |
| S5 Strategy-conflicting text | any | `strategy_conflicts` non-empty, text kept, `no_change=true` | as S1 | Passthrough; the conflict is a reviewer warning at N25, never a cut. |
| S6 Song with direct-address intro | one `direct_address`, rest `singing` | whatever B sends | N19 not run (our gate) | No voice over the song; flagged. |
| S7 Old N03 artifact (no `speech_kind`), music present | legacy payload | `voiceover_required=true` | N19 not run | Unknown plus music is treated as singing. |

## 6. Integration checklist (after both sessions finish)

1. `git status` shows no file edited by both sessions; `uv run bash scripts/lint.sh` passes on the merged tree.
2. C1 adopted: `grep -n "speech_kind" creative/inputs.py creative/minimal_edit.py creative/fact_checks.py` shows reads; the global `performance` flag is gone.
3. C2 keys present: run `smoke_creative_nodes.py` on the Reel 01 fixture and confirm the N14 payload has `voiceover_required` and the N15 payload has `edit_rules.no_change` and `edit_rules.audio_plan.voiceover_required`, also inside an N18 `revised_copy` / `revised_edit`.
4. C4: run `check_render_review_contract.py` against the final `resolve_node.py` (codes still in `REPLACEMENT_FIX_CODES`).
5. C5: N15 payload has `edit_rules.end_card.decision`; with a singing source it is `none`.
6. All four check scripts pass on the merged tree.
6b. C7: a no-change run passes N16 without `blocked`, N20 reports `keep_source_audio` with no voiceover warning, and N22 returns a result for the 720x1280 / 44.1 kHz passthrough of Reel 01.
6c. C1b: on Reel 01 the live N03 v1.1 box for "OFFICIAL ARTIST ANNOUNCEMENT" has y within 0.02 of 0.60 and a window within 300 ms of 37.5-42.4 s (values measured by the other session).
7. One live N03 run on a concert reel and one on a talking-head reel: kinds are `singing` and `direct_address` respectively; `transcript` of the concert reel is empty.
8. One pipeline run per scenario S1, S2, S4 through `run_campaign_pipeline.py` up to N25 (renders happen in that later step, not in this plan): node order matches section 5; the S1 final asset has `render.passthrough=true`.
9. Review UI: open the S1 and S4 runs and confirm the chips and the "Changes to the video" block.
10. X5 check: an S4 variant where the localized URL equals the source URL yields `no_change=true`, not an identical-text replacement.

## 7. Open questions

None blocking. Two defaults were chosen and can be reversed later without rework:
- D7 (no subtitles for untranslated dialogue) can be switched on once C6 exists.
- D10 sends a no-change render to N25 even if N22 reports a failure; the reviewer sees the N22 result. If the team prefers to stop such runs, change one line in `route_after_n22`.
