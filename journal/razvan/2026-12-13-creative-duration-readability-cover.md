# 2026-12-13 — Creative layer: voiceover duration, caption readability, source-text cover, strategy conflicts (razvan)

Task: fix the creative-layer defects seen in the real Reel 01 run (`6a405fdf-…`, en → ro, 15.1 s output):
voiceover 24.1 s on a 15.1 s video (N20 fell back to source audio), captions at 30.8 / 81.4 chars/s and one on a
467 ms scene, localized captions overlapping burned-in English text (N23 critical), and the source artist poster
("OFFICIAL ARTIST ANNOUNCEMENT / KEN CARSON …") kept though the approved strategy says the line-up is not announced.
I did not touch `media_render/*`, `media_analysis/*` or `media_validation.py`; another agent owns them.

## What changed

### Shared budgets: `creative/timing.py` (new)
- `planned_output_ms(source, max, min)` = min(source, placement max, max(15 000 ms, placement min)). N14 and N15 both
  use it as the target output length. N14 runs before N15, so budgeting against the source duration (42.6 s) would
  bring the bug back.
- Speech rates (words/s, chars/s including spaces): en 2.6 / 10.5, ro 2.4 / 10.5, bg 2.3 / 10.0, de 2.3 / 10.5,
  default 2.4 / 10.5.
  - Word rates are the natural ad pace.
  - Char rates are calibrated on 3 measured OpenAI TTS clips (gpt-4o-mini-tts, voice coral; ffprobe):

    | Text | Measured | First estimate (14.5–15 chars/s) | Final estimate |
    | --- | --- | --- | --- |
    | ro, 133 chars | 11 664 ms | 10 333 ms | 13 226 ms |
    | ro, 175 chars | 16 512 ms | 12 681 ms | 17 226 ms |
    | en, 162 chars | 15 600 ms | 12 538 ms | 16 429 ms |

    The first estimate was 13–30 % too low. The final one is conservative by +4–13 %.
  - Estimate = max(words/wps, chars/cps) + 250 ms per sentence end after the first.
- Voiceover budget = 85 % of the target: `max_words = floor(0.85·T·wps)`, `max_characters = floor(0.85·T·cps)`. For
  15 s ro that is 12 750 ms, 30 words and 133 characters.
- Caption rules: `MAX_CAPTION_CPS = 17`, `MIN_CAPTION_MS = 1200`. cps is computed exactly as N20 does
  (`len(text.strip()) / scene seconds`, `media_render/captions.py`).

### N14 / N18 voiceover (`copy_service.py`, nodes, `inputs.voiceover_budget_for`)
- The copy context gets `voiceover_budget` (target, max_words, max_characters, rule) and a tighter
  `field_limits.voiceover_text`.
- `fit_voiceover` runs after the copy call. It estimates the duration. If the estimate is over budget, it makes one
  bounded call (`VoiceoverShorteningResponse`, using the same prompt's "shortening mode"). If the text is still too long, it cuts at a
  sentence boundary (`cut_to_budget`, never mid-word). The N18 revision goes through the same service.
- Payload: `voiceover_budget` (budget, initial/final estimate, word/char counts, action, within_budget) and
  `voiceover_estimated_ms`. N15 reads the latter.

### N15 deterministic post-processing (`creative/edit_rules.py` new, `edl.py` orchestration, `edit_service.py`)
The rules run in this order after the LLM brief:
1. **Strategy conflicts** (`detect_strategy_conflicts`). Topics are switched on by restrictive wording in
   brand_constraints / scene_instructions, and by every unresolved claim. The wording is matched in several
   languages, accent-insensitive: line-up/artists, unapproved discounts, superlatives. Other inputs:
   - quoted phrases from unresolved claims;
   - model flags (`strategy_conflicting_text_ids`, new brief field);
   - artist-name propagation: a short name-like OCR item shown at the same time as a line-up announcement is
     treated as an artist name. Any other OCR text containing that name is flagged too. Names that appear in the
     approved strategy prose are skipped, so the brand is never flagged.

   Nothing is hardcoded to an artist.
2. **Trim or cover** (`apply_conflicts`). Conflict spans are processed shortest first. A span is cut out of the edit
   only if the edit stays ≥ max(8 s, verified minimum). Otherwise the span is marked "cover". Each decision goes into
   `non_translation_changes` and `edit_rules.strategy_conflicts`.
3. **End card** (`choose_end_card`). It uses the last clean ≥ 1.5 s window of the requested scene and never cut frames.
   If that scene has no such window it falls back to other kept scenes. Sequence frames that repeat the card frames are subtracted.
4. **Duration**. Kept segments are extended inside their own scene up to max(8 s, verified minimum,
   ceil(voiceover estimate / 0.85)). The edit is never sized to the bare estimate, so the 15 % headroom stays.
   Scenes shorter than 1.2 s that would have to hide off-strategy text are dropped, then the edit is extended again.
   Segments are never merged across scene ids, because `validate_edit_plan` requires a range inside one scene.
5. **Caption readability** (`enforce_caption_timing`). In order: shorten at a clause boundary, move to a free
   neighbouring scene where it fits, or drop. `final_caption_check` makes sure no caption ships at > 17 cps or < 1.2 s.
6. **Caption placement** (`place_captions`, `cover_box`). The caption box covers the scene's in-zone OCR boxes:
   - Box shape: full safe-zone width, union of the OCR boxes + 0.015 margin, at least 0.12 high (two lines at the
     render's base size), at most 0.24 high, shifted (not shrunk) to stay inside the zone.
   - `clear_box` then pulls box edges back so the opaque box does not clip burned-in text it does not cover. For
     example, the POV cover box ends at x 0.845, clear of the "BEACH, PLEASE!" logo at 0.85. If no edge works, the
     text is reported as leakage `caption_overlaps_uncovered_text`. The end-card box gets the same check.
   - Off-strategy "cover" text on a scene without a caption gets a fallback caption: the localized hook or caption
     lines, cps-checked.
   - The end-card box (≥ 0.2 high) also covers "cover" text seen in its background frames.
   - Text that cannot be covered (outside the safe zone, too large, a second region, no caption) is listed in
     `edit_rules.source_text_leakage` and in the warnings, with a `strategy_conflict` flag for N23/N24.
- `edit_payload.edit_rules` reports, for each caption: duration, chars, cps, `within_limits`, box and covered OCR
  ids. It also has the conflicts with their action, the leakage, the end card, and output / target / required duration.
- `non_translation_changes` now puts the deterministic notes first, with the cap raised from 10 to 20.
- N15 prompt context adds:
  - OCR `evidence_id` + `box`;
  - `strategy_constraints` (brand constraints, unresolved claims, scene instructions);
  - `target_output_duration_ms`, `minimum_output_duration_ms`, `voiceover_estimated_ms`;
  - `caption_rules`.
- N17 (`evaluation_service.video_context`) now gets `source_text_handling` (covers, conflicts with their action, what
  stays visible). Without it, gpt-5.4 read "kept frames with off-strategy text" as "visible" and blocked with a critical issue.
- The EDL is still built through `to_edit_decision_list` → `EditDecisionList.model_validate`. Operations are
  unchanged (`caption`/`trim`/`reorder`/`keep`/`end_card`), so N16 stays compatible.

### Prompts (new files; v1.0 untouched; selected in `creative/llm.py::_PROMPT_VERSIONS`)
- `draft_localized_copy/v1.1.md`, `revise_draft_once/v1.1.md`: voiceover budget section, voiceover shortening mode,
  and caption lines of about 40 characters.
- `plan_video_edit/v1.1.md`: duration and readability rules, covering burned-in text, and the strategy-conflict rule
  with `strategy_conflicting_text_ids`.
- `evaluate_draft` stays at 1.1.

### Smoke (`backend/scripts/smoke_creative_nodes.py`)
- `--fixture builtin|reel01` and `--target-language bg|ro|de|en`.
- `--live` now uses `FallbackAIClient(build_client(settings.AI_PROVIDER), configured_fallback_models(model))`
  instead of the hardcoded Gemini client.
- `--rules-check` runs the deterministic N15 rules with no provider, on the reel01 fixture and an adversarial brief.
- The output prints VO budget/estimate, the per-caption table, conflicts, leakage and the end card.
- New fixture `backend/scripts/fixtures/creative-reel01-en-v1.json`. It holds the real N02/N03/N12 payloads of run
  `efd0bd6f` (captured before the workflow tables were emptied during this session) plus the N13 approval of the
  insufficient_evidence strategy. Gemini is not needed.

## Files touched
- `backend/app/infrastructure/workflows/campaign_generation/creative/`: `timing.py` (new), `edit_rules.py` (new),
  `edl.py`, `edit_service.py`, `copy_service.py`, `inputs.py`, `llm.py`, `draft_localized_copy_node.py`,
  `revise_draft_once_node.py`, `evaluation_service.py`
- `backend/app/infrastructure/ai/prompts/campaign_generation/{draft_localized_copy,revise_draft_once,plan_video_edit}/v1.1.md` (new)
- `backend/scripts/smoke_creative_nodes.py`, `backend/scripts/fixtures/creative-reel01-en-v1.json` (new)

## Checks
- `ruff check`, `ruff format --check`, `mypy`, `ty check` on `creative/` + the smoke script: all clean.
- Dry runs: `--fixture builtin --target-language en`, `--fixture reel01 --target-language ro|de`, 7/7 attempts OK.
- `--rules-check` (adversarial brief) passed. Result:
  - 467 / 833 / 806 ms scenes dropped;
  - over-long caption made readable by extending its scene (54 ch in 8.1 s = 6.63 cps);
  - output 12.9 s, at least VO 11 s / 0.85;
  - caption boxes end at x 0.845, clear of the logo;
  - poster span 37 800–41 800 cut;
  - end card moved to clean frames 35 300–37 800 with a box over the POV line;
  - only the out-of-zone "BEACH, PLEASE!" logo left visible.
- Live, gpt-5.4 via OpenAI. Each run is about 7–8 calls and ~30k input tokens. No Gemini calls.
  - **Reel 01 → ro**
    - VO: estimate 13 207 ms (28 words), shortened by one call to 11 583 ms (26 words, 157 chars). Budget 12 750 ms (30 words / 184 chars).
    - Edit: 18.5 s output, required ≥ 11 883 ms.
    - Captions: 4200 ms, 25 ch, 5.95 cps; 11 800 ms, 33 ch, 2.8 cps. Both boxes (0.10, 0.15, 0.80×0.12) cover the
      POV line ocr-1 (0.17, 0.15, 0.65×0.05).
    - End card: box 0.20 high over the POV line.
    - Conflicts: ocr-3/4/5 (poster) trimmed. ocr-1 (POV naming the artist, 0–42.6 s) covered. Both are recorded in `non_translation_changes`.
    - Leakage: only `BEACH, PLEASE!`, outside the safe zone, not a conflict.
    - N17: `review_required`. The only issues are strategy-level: no approved CTA/offer upstream, plus the logo
      warning. There is no critical artist issue, whereas the run before the `source_text_handling` change had a
      critical one and came out `blocked`.
    - N18: revised VO 12 000 ms ≤ 12 750 ms.
  - **Reel 01 → ro, re-run on the final code**
    - N14: 11 583 ms (26 words), within budget with no shortening needed.
    - N15: 11.9 s output, required 11 883 ms.
    - Captions: 5583 ms, 25 ch, 4.48 cps; 3800 ms, 19 ch, 5.0 cps. Both cover ocr-1.
    - Conflicts and leakage: same as above.
    - N17: `review_required`. Warnings: offer not approved, and `end_card_missing_cta`, because the model chose
      "NIBIRU, Costinești" as end-card text.
    - N18: VO 10 333 ms; captions 5.24 / 4.37 cps.
  - **Final code (after the 85 % headroom, `clear_box` and recalibration), Reel 01 → ro**
    - VO: 14 274 ms (25 words), shortened by the LLM to 12 464 ms (22 words, 123 chars). Budget 12 750 ms / 133 chars.
    - Edit: 17.5 s output, required ≥ 14 664 ms = ceil(12 464 / 0.85). The VO fills 71 %.
    - Captions:

      | Duration | Length | Speed |
      | --- | --- | --- |
      | 5200 ms | 25 ch | 4.81 cps |
      | 9767 ms | 33 ch | 3.38 cps |

      Both boxes are (0.10, 0.15, 0.745×0.12): they cover ocr-1 and the right edge at 0.845 is clear of the logo.
    - End card: box 0.745×0.20 over the POV line.
    - Conflicts: poster (ocr-3/4/5) trimmed, POV covered.
    - N17: `review_required`. N18: VO 10 845 ms; captions 5.0 / 2.4 cps.
  - **Final code, builtin → en**
    - VO: 15 571 ms, shortened and then sentence-cut to 9167 ms (91 chars).
    - Captions: 11.89 / 6.59 / 3.96 / 16.84 cps, all ≥ 1.9 s.
    - N17: `blocked` / `strategy_change_required`. See the fixture limitation under Known limitations.
  - **Romanian-source builtin fixture → en**
    - VO: 13 692 ms (33 words), shortened by the LLM to 12 538 ms (30 words). Budget 12 750 ms (33 words / 191 chars).
    - Captions: 6.76 / 6.59 / 3.96 / 16.84 cps, all ≥ 1.9 s. They cover ocr-2 and ocr-3.
    - N17: `review_required` (cultural fit / differentiation).
    - N18: revised VO 10 615 ms, via LLM shortening plus a sentence cut.

## Architectural notes (for Razvan)
- New N15 brief field `strategy_conflicting_text_ids` and new payload keys `edit_rules`, `voiceover_budget`,
  `voiceover_estimated_ms`. All are additive.
- The voiceover shortening reuses the N14/N18 prompt in a documented "shortening mode" rather than a separate prompt
  file.
- **Handoff to the render agent.** Covering only works if the caption backing is opaque and fills the whole
  `overlay_box`.
  - Today `media_render/compiler.py` draws per-line `drawtext box=1 boxcolor=black@0.35`. That backing is translucent
    and sized to the text lines.
  - A two-line caption is vertically centred in the box (0.15–0.27), so its line boxes span about 0.17–0.25. The top
    of the POV line (0.15–0.17) would show through, and at 35 % opacity the text underneath stays readable.
  - The backing must be a `drawbox` over the full `overlay_box`, opaque or nearly so, for caption cues.
  - End-card frames are already blurred (sigma 28) and darkened 55 %.

## Known limitations / follow-ups
- The char rates are calibrated on OpenAI TTS only (the N19 fallback). The primary provider is ElevenLabs, which is
  probably faster, so the estimate errs on the short side for it. Comparing N19's `voiceover_duration_ms` with
  `voiceover_estimated_ms` on real runs is the ongoing check. The VO budget gives max_words and max_characters; the
  character limit is the binding one.
- Conflict detection only sees OCR text. Off-strategy visuals with no text (logos, faces) depend on the model flag.
  Name propagation needs a co-timed announcement item.
- One caption box per scene. A scene with two separate source-text regions covers the strategy conflict first and
  reports the other region as leakage.
- `planned_output_ms` caps at 15 s by default when N11 is unverified. The model often plans 17–19 s, which is fine
  for the VO (it is under budget), but the target is advisory.
- The model chooses the end-card text freely. One run had no CTA (N17 `end_card_missing_cta`). Another had 5 lines,
  which may overflow the 0.2-high box at 84 px. This is not enforced yet.
- With builtin → en, the hand-written N12 is a Bulgarian-market strategy. One live run was correctly
  `strategy_change_required` (US target vs Bulgarian travel framing). This comes from the fixture, not the rules.
- No N03 payload exists for Reels 06/09 (DB emptied, Gemini quota scarce). The second language was checked on the
  Romanian-source builtin fixture.
