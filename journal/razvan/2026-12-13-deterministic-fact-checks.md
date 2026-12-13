# 2026-12-13 — N17 deterministic fact checks (razvan)

Task: N17 (evaluate_draft) is gpt-5.4 grading gpt-5.4's own copy, with no independent check. No second model is
available: Gemini quota is reserved for video and the Anthropic key returns 401. So I added deterministic validators
to the shared evaluation path. Both N17 and N18's re-evaluation go through it. A mid-task product rule update added a
sixth check (minimal-change video) and reviewer-warning handling for artist names that stay visible in the source
footage.

## Files
- `backend/app/infrastructure/workflows/campaign_generation/creative/fact_checks.py` (new): validators, the
  `FactCheckInputs` / `FactCheckReport` types, and input builders (`copy_fields`, `video_fields`, `media_inputs`,
  `research_texts`, `lineup_unannounced`).
- `creative/evaluation_service.py`:
  - `build_evaluation_input` has three new optional kwargs: `source_text`, `research_payload` (N10) and
    `source_media` (`{"N02","N03"}`). It returns a private subclass (`_FactCheckedDraftInput`) that carries the
    `FactCheckInputs` as a pydantic PrivateAttr. The attribute is not serialized, so the LLM context is unchanged.
  - `run_evaluation` calls `fact_check_draft(draft_input, video)` before the LLM call and passes the findings to the
    model as `deterministic_fact_checks`.
  - `apply_fact_checks` puts the fact issues first in `evaluation.issues`, so the 40-item actionable cap never drops
    them. Any critical fact issue sets `overall_status="blocked"`, the same rule `nodes/evaluate_draft.py` applies to
    its own gates. `provider_evaluation` stays the raw model output.
  - `EvaluationOutcome.fact_checks` (default `{}`) is written to the payload as `fact_checks`.
  - `video_context` now also passes each scene's `evidence_ids` and `text_replacements`, plus the conflict
    `start_ms` / `end_ms`.
- `creative/evaluate_draft_node.py`: passes `original_text`, `N10`, `N02` and `N03`. `INPUT_NODES` now also includes
  N02, N03 and N10 for lineage.
- `creative/llm.py`: **one-line change only**, `"evaluate_draft": "1.1"` → `"1.2"` in `_PROMPT_VERSIONS`.
- `backend/app/infrastructure/ai/prompts/campaign_generation/evaluate_draft/v1.2.md` (new, copied from v1.1; v1.1
  is untouched):
  - Adds the `deterministic_fact_checks` input. These findings are authoritative and must not be re-raised or
    contradicted.
  - Adds the minimal-change video rule.
- `backend/scripts/check_creative_facts.py` (new): `--dry-run` runs the offline case table; `--live --fixture reel01`
  makes one real N17 call.

## Rules and severities
Each check is listed as: rule, then code(s) and severity.

1. **URL / domain**
   - Exact host in the product record: ok.
   - Same registrable domain as a product-record host but a different host: `fact_url_host_mismatch`, **warning**.
     The org record outranks the source copy. Hosts that sit near ticket words in the record ("Bilete pe X") are the
     expected CTA host.
   - Host found only in the source copy, with no record host on that domain: ok.
   - Unrelated domain: `fact_url_unknown_domain`, **critical**.
2. **Numbers**
   - The support set is every number in the product facts, the source copy and the N10 strings. URLs, UUIDs and hex
     ids are stripped first.
   - Day-month ranges `a–b` (also "a și b", "a and b") add `b−a+1` and `b−a`, so "7–11 iulie" supports "5 zile".
   - A currency-adjacent number (EUR, €, lei, RON, лв, BGN, $, £) must match an on-record (amount, currency) pair.
     Otherwise `fact_unsupported_price`, **critical**. "14 EUR" therefore fails even though 14 (the age) is on record.
   - Any other unsupported number: `fact_unsupported_number`, **warning**.
   - Thousands separators are normalized (1.500 / 1,500 → 1500).
3. **Language**
   - Applies to segments of at least 3 words. Words found in the product record or source copy are skipped (e.g.
     "Beach, Please!").
   - A wrong script (bg needs mostly Cyrillic letters; ro/de/en need mostly Latin), or a segment of at least 4 words
     with 2 or more stopwords of another language and zero target stopwords or diacritics:
     `fact_wrong_language`, **critical**.
4. **Scripts**
   - A token that mixes scripts (via the Unicode name prefix): `fact_mixed_script_word`, **critical**. This catches
     "Руמния".
   - A token in a script that is neither the target's script nor Latin: `fact_foreign_script_word`, **critical**.
5. **Line-up**
   - Active only when the brand constraints, unresolved claims, objections or product facts contain a line-up/artist
     word together with a "not announced / urmează / în curând / TBA / предстои / noch nicht" cue.
   - A candidate name is 2 or more consecutive capitalized tokens or an all-caps word of at least 4 letters. Runs
     break at commas and brackets, and leading stopwords are dropped ("Cu Travis Scott" → "Travis Scott").
   - A candidate is allowed if every token is in the product record, source copy, strategy text, target country,
     month names, or a common lower-case word stem (4-letter prefix) in the copy.
   - German: only multi-token names, because German capitalizes nouns.
   - A new name in copy, captions, replacements, voiceover or the end card: `fact_unannounced_lineup_name`,
     **critical**.
   - Names in N03 OCR, i.e. still visible in the unchanged source footage: a single `fact_source_artist_visible`
     **warning** for the reviewer.
6. **Minimal change** (product rule from the coordinator)
   - Scene operation other than `keep`, `mute` / `replace_voiceover` audio, or a source coverage gap of more than
     500 ms with no recorded reason (scene `evidence_ids`, or an N15 strategy conflict over that range):
     `fact_unjustified_edit`, **warning**.
   - Cut, reorder or audio change over music or singing: `fact_music_edit`, **critical**, whatever the reason.
     "Music" means the whole source when N03 `music_present` is set.
   - A text replacement whose `source_text` is the product/brand name or a capitalized name-like phrase:
     `fact_replaced_brand_text`, **warning**.

Every issue has a `suggested_fix`, so warnings also become actionable issues for the N18 revision prompt. Codes stay
the same across N17 and N18 (`dispositions` / `still_critical` match by code).

`fact_source_artist_visible` is handled as reviewer-only (`REVIEWER_ONLY_CODES`):
- It is listed in `_NOT_REVISABLE`, so it is not an actionable issue and does not force `needs_revision`.
- It is left out of the `deterministic_fact_checks` context sent to the model.
- It stays in `fact_checks` and in `evaluation.issues`.

When N02/N03 are missing, the check details record a `skipped` / `source_names_skipped` reason instead of silently
passing.

## Checks run
- `ruff format`, `ruff check` and `mypy` on `fact_checks.py`, `evaluation_service.py`, `evaluate_draft_node.py`,
  `check_creative_facts.py` and `revise_draft_once_node.py` (mypy only): clean.
- `ruff check` reports I001 (unsorted `typing` import) on `llm.py`. That was there before my change and comes from the
  other agent's edits; I left it alone.
- `uv run python scripts/check_creative_facts.py --dry-run`: **10/10 as expected**. The copy and EDL come from the real
  run 553147d6 (`output/pipeline/creative-smoke-reel01-ro.txt`). The good copy uses a new-style keep EDL.

  | Case | Findings |
  | --- | --- |
  | good copy, fixture record (`beach-please.ro`) | none (plus the `fact_source_artist_visible` reviewer warning: "Ken Carson" in the source OCR) |
  | good copy, seeded org record (`tickets.beach-please.ro`) | `fact_url_host_mismatch` warning only |
  | CTA `beachplease-tickets.com` | `fact_url_unknown_domain` critical |
  | caption "Doar 149 EUR azi" | `fact_unsupported_price` critical |
  | headline "3 scene" | `fact_unsupported_number` warning |
  | English sentence in the RO body | `fact_wrong_language` critical |
  | voiceover "Руמния" | `fact_mixed_script_word` critical |
  | "Cu Travis Scott live!" | `fact_unannounced_lineup_name` critical ("Travis Scott") |
  | replacement of "BEACH, PLEASE!" | `fact_replaced_brand_text` warning |
  | old N15 EDL (caption/caption/end_card, cuts) | 3× `fact_music_edit` critical + 3× `fact_unjustified_edit` warning |

  The dry-run also pushes each case through `apply_fact_checks` + `summarize`, using a clean stub model evaluation (all
  scores 2/2, no issues):
  - Every case with a critical finding → `blocked`, `needs_revision=True`, and the fact code is in
    `actionable_issues`.
  - Warning-only cases → `ready_for_revision`, `needs_revision=True`.
  - Good copy → `ready_for_revision`, `needs_revision=False`, with `fact_source_artist_visible` not actionable.

- Live, one N17 call (`--live --fixture reel01`, OpenAI gpt-5.4, run 370a0055, prompt
  `campaign_generation.n17.evaluate_draft@v1.2`, 2 691 in / 1 537 out tokens):
  - The payload has `fact_checks` with `status=warnings`. All checks passed; the only finding is the
    `fact_source_artist_visible` warning for Ken Carson. Inputs: 13 fields, 3 facts, 1 source text, music 0–42 606 ms.
  - The model still raised its own `video_unannounced_lineup_risk` **critical**, asking to cut or blur the footage.
    The deterministic issue did not cause the `blocked` status; this model issue did.
  - I then added the minimal-change paragraph to v1.2: never request cuts, blur or audio changes; source-footage names
    are reviewer warnings and must not be re-raised. v1.2 was created in this session and had not shipped. That
    amended wording has **not** been re-run live (call budget).
  - An earlier attempt (run d3909bd4) made the LLM call but crashed in the script's print (wrong attribute name).
- After the live run I made `fact_source_artist_visible` reviewer-only: it is no longer sent to the model and no
  longer actionable. The live evidence above predates that change and the v1.2 amendment. The offline status-path
  table covers the deterministic behaviour.

## Limitations / open risks
- **N18 can report a false "fixed".** Without N02/N03, the re-evaluation produces no `fact_music_edit`, no gap-based
  `fact_unjustified_edit` and no source-name warning. `dispositions` / `still_critical` match by code, so an N17
  music-cut critical would count as resolved even if the re-planned EDL still cuts music. The payload now shows
  `skipped` for these checks.
- **N18 coverage is partial.** N18 calls `build_evaluation_input` without `source_text`, `research_payload` or
  `source_media`, and I don't own that file. In N18 the checks therefore run against product facts and strategy text
  only: no source copy, no N10 values, no music ranges and no OCR. The URL "source-only" allowance and the music-edit
  critical do not apply there. Fix for the N18 owner: pass three kwargs in its `build_evaluation_input(...)` call:
  `source_text=generation_input.original_text, research_payload=output(state, "N10"),
  source_media={"N02": output(state, "N02"), "N03": output(state, "N03")}`.
- The registrable domain is the last two labels, so `.co.uk`-style suffixes are a known gap.
- Number words ("five", "cinci") are not parsed. N10 support is a flat string scan of the whole payload, so a number
  anywhere in research text counts as support.
- The line-up heuristic misses single-word names (e.g. a mononym artist written in Title Case). A capitalized
  multi-word place name that is not on record and not a common stem could be a false critical. The Romanian Black Sea
  and similar names rely on the product facts and source copy.
- The language heuristic is limited to ro/bg/de/en stopword lists; other targets get the script check only.
- The music rule treats the whole source as music when N03 says `music_present`, so any cut on music reels is
  critical. That matches "music never touched" but is strict.
- The model can still add its own critical issues that contradict the deterministic ones. The v1.2 wording addresses
  this but has not been verified live.
