# 2026-12-13 - Creative N14/N15: minimal-change localization, CTA-safe voiceover, ElevenLabs calibration

Contributor: razvan (agent). Task: creative package follow-up (CTA in voiceover,
captions, duration, TTS calibration). Mid-task, a product decision from the user
changed the direction (see "Direction change"). Files owned by other agents
(research, `evaluation_service.py`, `evaluate_draft_node.py`, `fact_checks.py`,
`evaluate_draft` prompts, media_render, media_validation) were not touched.

## Direction change (user rules, relayed by the coordinator)

"The video must differ as little as possible from the original - only the
elements specific to the source country (e.g. text)." "If it's an artist singing
it's irrelevant to change the video; in general change the video rarely." No
motion graphics, no reordering for a better hook. So the original brief's
"at least 4 caption lines in the edit", "max 15 s duration" and "end card at most
3 lines" goals were **dropped**. What was kept: the CTA-preserving voiceover
shortening and the ElevenLabs calibration, used only when a voiceover is needed.

## What changed

### N15: minimal-change edit (`creative/minimal_edit.py`, new; `edit_service.py`; `edl.py`)
- **Default is KEEP.** N15 outputs the full source in its original order and
  length: one `keep` scene `source-full` (0 to duration). It splits into the N02
  scenes only if one scene would carry more than 20 replacements. There is no
  15 s target any more, and no trim, reorder or end card.
  `timing.planned_output_ms` now returns the full source length, capped only by
  a verified placement maximum. N15 does not cut when the source is longer than
  that maximum; it adds a warning. The `self_check` no longer requires "a change
  beyond translation" and no longer fails on the verified maximum.
- **On-screen text decisions.** Code rules force CHANGE for price/currency, CTA,
  URL, phone and legal/age notices (`rule_reason`). For everything else the model
  (prompt `plan_video_edit` **v1.2**, `TextLocalizationResponse`) picks
  change/keep plus a kind (message, logo, brand_name, artist_name, place_name,
  lyrics). It also writes the localized text, within `max_characters`, which is
  1.2 x the source length + 2. If the source is already in the target language,
  everything is kept unless a rule forces a change.
- **Replacements.** Each CHANGE item becomes a `TextReplacement` on
  `EditScene.text_replacements` (the contract the coordinator added in
  `artifacts.py`). It carries: the localized text, the OCR box expanded by 0.01
  on each side, a scene-relative window taken from the OCR time range, a reason,
  the source text and the evidence id. `to_edit_decision_list` gained a
  `text_replacements` argument.
- **Strategy conflicts are flagged, never cut.** The existing
  `detect_strategy_conflicts` still runs, but its output is now a warning
  ("flagged for human review (N25), never cut automatically"), and N15 sets
  status `review_required`.
- **No change at all:** a single full-length `keep` scene, no text, status
  `no_change`.
- The legacy planner (`LLMEditPlanner` / `build_video_edit_plan` with the
  trim/cover/end-card rules) is still in the code for an explicit, recorded
  country exception. It is not wired by default. `--rules-check` still passes.

### N14/N18: audio plan and voiceover (`minimal_edit.classify_audio`, `copy_service.py`, both nodes)
- N03 speech is classified as `singing`, `dialogue` or `direct_address`:
  - `singing`: N03 `music_present` is true and an N03 note mentions vocals,
    singing, concert or performance.
  - `direct_address`: the speech contains offer or CTA terms.
  - `dialogue`: everything else.
- A voiceover is required **only** for direct-address speech in a language other
  than the target. Otherwise:
  - `voiceover_text` is null (`legacy_short_draft` is null),
  - `voiceover_required: false` and `audio_plan` are added to the N14 payload,
  - the voiceover budget is not sent to the prompt,
  - `audio_action=keep` on every scene. If a voiceover is needed, the scenes use
    `mix_approved`.
- **CTA-preserving `fit_voiceover`:**
  - CTA elements are the URL/domain and the multi-digit numbers (price) in the
    copy's CTA; if there are none, a ticket keyword (bilet/билет/ticket/karte).
  - The closing CTA sentence is the last sentence that contains an element (else
    the last sentence). It is always kept.
  - Only the body before it goes to the shortening LLM call, with a reduced
    budget. Body sentences are then cut from the end, so the hook stays.
  - If the CTA sentence alone is over budget, words without CTA elements are
    removed from its front. The sentence is never dropped.
  - The report records `cta_present`, `cta_elements` and `tts_provider`. A
    warning is added if the CTA is missing.
- The sentence splitter (`timing._SENTENCE_END`) now splits only before an
  uppercase letter or a digit, so "Beach, Please! revine..." stays one sentence.

### Timing / calibration (`timing.py`, `scripts/calibrate_tts_speech_rate.py`, new)
- `SPEECH_RATE` is now keyed by (provider, language).
- `active_tts_provider()` mirrors N19's chain: the primary provider if it has a
  key, otherwise the fallback.
- `estimate_speech_ms(..., provider=None)` uses the rates of that provider.
- The calibration script synthesizes 4 fit texts and 1 held-out text per
  language, with exactly N19's model and voice, measures them with ffprobe, and
  persists nothing (`--dry-run` / `--live`). It made 20 ElevenLabs calls in all.
  Log: `output/pipeline/tts-calibration-elevenlabs.txt`.

| lang | chars/s | words/s | held-out error (fitted) | old OpenAI-based estimate |
|---|---|---|---|---|
| ro | 14.1 | 2.42 | +1.8% | +25.5% |
| bg | 13.8 | 2.38 | -2.2% | +28.4% |
| de | 14.3 | 2.33 | +6.2% | +27.7% |
| en | 15.3 | 2.82 | **-16.5%** (fails ±10%) | +16.1% |

Errors were refit offline with the new sentence splitter, from the same
durations. `ELEVENLABS_VOICES` is `{}`, so **every language was measured on the
default voice `JBFqnCBsd6RMkjVDRZzb` (George)**. The rows are only valid for that
voice. The en miss is an underestimate on the URL + price sentence (English
spells out "one hundred eighty-nine euros"); en was not re-tuned on its
held-out text. The OpenAI rows are unchanged.

### Handoff from the fact-checks agent (applied)
- `revise_draft_once_node.py`: N18's `build_evaluation_input(...)` now also gets
  `source_text=generation_input.original_text`, `research_payload=output(state, "N10")`
  and `source_media={"N02": ..., "N03": ...}`. Without them, re-evaluation would
  skip the music-cut, footage-gap and source-name checks.
- `llm.py`: kept `_PROMPT_VERSIONS["evaluate_draft"] = "1.2"`. The `typing`
  import is sorted (ruff --fix).
- Re-verified with ruff, mypy and the fake-provider smoke (7/7 attempts, no
  failures).
  The live `-v2` logs were produced before this change.

## Checks
- `ruff check`, `ruff format --check` and `mypy` on `creative/`,
  `scripts/calibrate_tts_speech_rate.py` and `scripts/smoke_creative_nodes.py`:
  clean.
- Fake-provider smoke (`smoke_creative_nodes.py --fixture reel01
  --target-language ro`, with a canned `TextLocalizationResponse`): N15 OK.
  `--rules-check` (legacy planner): passed.
- One-off check of the CTA-safe voiceover. Input: the original N14 ro VO plus
  " pe beach-please.ro", 11 657 ms estimated (ElevenLabs), with the LLM forced to
  fail so the code path is exercised:
  - budget 10 200 / 6 800 ms gives "5 zile de hip-hop la mare. Bilete de la 189
    EUR pe beach-please.ro." (6 035 ms), the hook and CTA kept;
  - 4 250 ms gives CTA only (3 306 ms);
  - 2 550 ms gives the shortened CTA "Bilete 189 EUR pe beach-please.ro."
    (2 479 ms).
  `cta_present=True` in every case.
- Live (gpt-5.4), `output/pipeline/creative-smoke-reel01-ro-v2.txt` and
  `-bg-v2.txt`:
  - N03 for reel01 is music: "Concert performance audio with vocals over trap
    beat". All 9 speech segments are `singing`, so **no voiceover**
    (`voiceover_required=False`, `voiceover_text` null) and `audio=keep`.
  - EDL: 1 `keep` scene, 0-42 606 ms (the full 42.6 s), no end card.
  - Replacements, ro:
    - ocr-1, 0-42 606 ms, box (0.16, 0.14, 0.67x0.07): POV line -> "POV: e
      iulie 2027 și Ken Carson face show pe scena Beach, Please!"
    - ocr-3, 37 800-41 800 ms: "OFFICIAL ARTIST ANNOUNCEMENT" -> "ANUNȚ OFICIAL
      ARTIST"
    - ocr-5, 37 800-41 800 ms: "GET YOUR TICKET NOW BEACH-PLEASE.RO" -> "IA-ȚI
      BILETUL ACUM BEACH-PLEASE.RO"
  - Replacements, bg: the same three items, in Bulgarian.
  - Kept: "BEACH, PLEASE!" (brand) and "KEN CARSON" (artist).
  - Flags for N25: ocr-1, ocr-3 and ocr-4 (line-up not announced).
  - N15 status `review_required`, self_check passed.
  - N17 verdict `blocked` in both languages. The new `fact_checks.py`
    (`fact_unannounced_lineup_name`, critical) blocks "Ken Carson" in the
    replacement text, and in bg also the "official artist announcement" label.

### Follow-up checks after the advisor review
- `no_change` path: fake run `--fixture reel01 --target-language en` (source
  already English). All OCR items are kept, there is 1 `keep` scene 0-42 606 ms,
  and there are 0 replacements. Status is now `no_change`; before, the
  plan-validation `review_required` hid it. N17 ran; N18 ended `blocked`
  (fake canned evaluation).
- Voiceover leak check (read-only, media_render): `compiler.py` keeps the source
  audio when every scene is `audio_action=keep`, even if a voiceover asset
  exists. A stale narration that N19 picks up from `short.saved_draft` would be
  synthesized (a wasted call) but not mixed into the render.
- `copy_payload` now also has top-level `short_title`, so persistence can store
  the localized Short name when `legacy_short_draft` is null.
  `tasks/campaign_internationalization.py` only updates the Short row from
  `legacy_short_draft`, so name and rationale are not persisted for no-voiceover
  runs until that reader also uses `short_title`. That file is not in my scope.

## Open issues / handoffs (raise to Razvan / coordinator)
1. **Policy conflict, N15 vs N17.** The product rule says to keep the conflicting
   artist content and flag it. The evaluation agent's critical
   `fact_unannounced_lineup_name` turns that into `blocked`. N18 then rewrites the
   POV line and drops the name (the ro revision: "POV: e iulie 2027 la Beach,
   Please!"), which goes against "translation, not new copy". The evaluation
   owner needs to downgrade this to a review flag when the text is a faithful
   localization of source content, or the coordinator needs to decide.
2. **N19 fallback (media_render, not mine).** `_approved_script` falls back to
   `short_drafts` or `short.saved_draft.voiceover_text` when N14 has none. It
   should honour `voiceover_required: false` in the N14 payload.
3. **No subtitles for dialogue speech yet.** Source-language dialogue (no offer)
   keeps its audio with no subtitles; subtitles would be the least invasive next
   step.
4. With the full-length target, a voiceover budget (only when one is needed) is
   about 85% of the source length.
5. The speech classification is a keyword heuristic on N03 notes and text. A
   source with spoken offers over music (an influencer talking over a beat)
   would be classified as `singing` if N03 notes mention vocals.
6. Calibration is valid only for the George voice; recalibrate when
   `ELEVENLABS_VOICES` is set. The en estimate fails the ±10% target.
7. `planned_output_ms` no longer applies `min_duration_ms` (the source is never
   lengthened). `DEFAULT_TARGET_OUTPUT_MS` is kept only for the legacy planner.

## Files touched
- `backend/app/infrastructure/workflows/campaign_generation/creative/minimal_edit.py` (new)
- `.../creative/edit_service.py`, `edl.py`, `copy_service.py`, `timing.py`, `inputs.py`, `llm.py`
- `.../creative/draft_localized_copy_node.py`, `revise_draft_once_node.py`
- `backend/app/infrastructure/ai/prompts/campaign_generation/plan_video_edit/v1.2.md` (new)
- `backend/scripts/calibrate_tts_speech_rate.py` (new), `backend/scripts/smoke_creative_nodes.py`
- Logs: `output/pipeline/tts-calibration-elevenlabs.txt`, `output/pipeline/creative-smoke-reel01-{ro,bg}-v2.txt`

## Round 2 (review against `docs/plans/sebi/minimal-change-localization-plan.md` §2.3 / §3)

I checked every finding in the code before fixing it. All of the ones I acted
on reproduced.

**`minimal_edit.py`**
- **X4.** The old `_PHONE` matched `12.07.2026` and `10-14.07.2026`. A phone
  number now has to start with `+`, `00` or `0`, and date shapes are excluded
  (`_DATE`). Spot check:
  - dates `12.07.2026`, `10-14.07.2026`, `7-11.07.2027` give None;
  - `0721 123 456`, `+40 …`, `0040…` give phone.
- **X5.** A forced or model "change" whose localized text equals the source
  text (casefolded, whitespace-normalized) is kept, with reason
  `identical_after_localization`. Forced items in a source that is already in
  the target language, with no localized text, are kept as
  `already_target_language`. Synthetic check: `beach-please.ro` →
  `beach-please.ro` is kept.
- **X1/X2/X3 (C1b).**
  - `classify_audio` uses each segment's N03 `speech_kind`. A missing or
    unknown kind is singing when music is present, otherwise it is inferred by
    regex. The global `performance` flag is gone.
  - Any singing segment forces `voiceover_required=False`, with
    `review_flag=True` when there is also direct-address offer speech.
  - The report includes `singing_present`.
- **X6.**
  - `_URL`: bare domains need a label of at least 3 characters, and the TLDs
    it/at/es (also common words) are dropped, so `do.it` no longer counts.
  - `_CTA` / `_LEGAL` now also cover ro, bg and de terms. The model's
    change/keep decision still covers anything else.
- **X7.** Replacements over the per-scene limit are listed in
  `edit_rules.dropped_replacements` and in a warning, and the status becomes
  `review_required`.
- **C5.**
  - `mandatory_disclaimers` reads quoted texts from strategy brand
    constraints or scene instructions that name a disclaimer, legal notice or
    "mandatory".
  - `decide_end_card` returns `add` only when such a text is not already on
    screen, no segment is singing, `lyrics_present` is false, and the source
    plus the card fits the verified maximum. Otherwise it returns `none` with
    a reason.
  - An end card is an `overlay` scene over the last 2.5 s, with the disclaimer
    verbatim, and `no_change` is false. It is reported as
    `edit_rules.end_card`.
  - Synthetic check: an `add` gives `keep` 0-10 000 ms + `overlay`
    7 500-10 000 ms (12.5 s total). With singing present it gives `none`.

**`inputs.py` (C1a)**
- Speech items carry `speech_kind`; anything not in the allowed set becomes
  `unknown`.
- `SourceText.lyrics_present` is read from N03.

**`fact_checks.py` (2c only)**
- Music ranges are now the per-segment singing ranges (same fallback rule).
- Limitation: music with no sung segments (instrumental only) no longer counts
  as a music range.
- I did not add the C5 "end-card scene without a valid add" critical: that is
  outside the 2c permission.

**`copy_service.py`**
- **X8.** A missing audio plan now means no voiceover.
- The copy context receives `audio_plan`; the transcript excludes sung
  segments, labels each segment with its kind, and no longer falls back to
  `short.transcript`.
- When a voiceover is required but empty, there is a warning and no
  `legacy_short_draft`.

**Prompts and model (X15)**
- New prompt versions: `draft_localized_copy` v1.2 and `revise_draft_once`
  v1.2, selected in `_PROMPT_VERSIONS`. Rule: `voiceover_text` is "" unless
  `audio_plan.voiceover_required`; only direct-address speech is localized;
  lyrics are never translated.
- `LocalizedCopyResponse.voiceover_text` now defaults to "".

**`edl.py` (X9)**
- Removed the dead append/remove pair for the verified maximum. Verified
  min/max durations are now N15 warnings in `edit_service`, not self-check
  failures.
- The N16 note about `text_replacements` is updated.

**C2**
- N18's `revised_copy` and `revised_edit` are built by the same
  `copy_payload` / `edit_payload`. They therefore carry `voiceover_required`,
  `voiceover_text` (null when no voiceover), `edit_rules.no_change` and
  `edit_rules.audio_plan.{voiceover_required,reason}`.

**Checks**
- ruff check, ruff format and mypy are clean.
- Fake smoke reel01 → ro: 7/7.
- Live smoke reel01 → ro: `output/pipeline/creative-smoke-reel01-ro-v3.txt`.
  - N14: `voiceover_required=False`. The fixture's N03 has no `speech_kind`, so
    all 9 segments fall back to singing because music is present.
  - N15: 3 replacements. ocr-1 POV line and ocr-3 announcement are
    source-language messages; ocr-5 is the CTA. There is no phone replacement
    and no identical-text replacement.
  - N15: full 42 606 ms, end card `none` ("no target-market disclaimer").
  - N17 `blocked` (unannounced line-up name; the policy conflict is still
    open); N18 `blocked`.
