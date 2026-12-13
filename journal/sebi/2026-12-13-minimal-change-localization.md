# 2026-12-13 Minimal-change localization (WP1, WP3, WP4, WP5)

Contributor: sebi. Plan: `docs/plans/sebi/minimal-change-localization-plan.md` (planner: Fable; implemented by Sonnet subagents, coordinated with the "Noduri de implementat" session, which owned `creative/*`, `media_render/*` except N19, `media_validation.py`, `artifacts.py`, research). WP2 (N23) has its own entry: `2026-12-13-wp2-n23-minimal-change-review.md`.

## Product rule (user decision, 2026-12-13)
The localized video differs as little as possible from the original. Only country-specific elements change (source-language message text, price/currency, URL, phone, legal notice, CTA). Music/singing is never translated and never gets a voice over it. Changes beyond translation only when they clearly help. Default is KEEP; a run with nothing to change exports the untouched source.

## What changed

### WP1 – N03 speech kinds and `box_2d`
- New prompt `transcribe_and_ocr/v1.1.md` (`campaign_generation.transcribe_and_ocr@v1.1`); service `media_analysis.transcribe_ocr.2+gemini.1`.
- Each `speech_segments[i]` has `speech_kind` ∈ `direct_address|dialogue|singing|unknown` (missing/invalid → `unknown`). All segments stay in time order, so `tr-N` ids (`creative/inputs.py`) do not shift.
- `transcript` / `low_confidence_spans` hold non-singing segments only; `speech_present` = any non-singing segment; new `speech_kinds`, `lyrics_present`, `ocr_box_format: "box_2d_1000"`; `music_present` kept.
- On-screen boxes requested as Gemini `box_2d` [ymin, xmin, ymax, xmax] 0–1000, converted to the unchanged persisted `x, y, width, height` (0–1). Old wire/persisted shapes still validate.
- Files: prompt v1.1 (new), `media_analysis/contracts.py`, `media_analysis/transcribe_and_ocr_node.py`, `scripts/smoke_media_analysis.py`, `scripts/check_n03_speech_kinds.py` (new).

### WP3 – Routing
- New `render_gates.py` (pure predicates over `node_outputs`): `audio_plan`, `source_has_singing`, `voiceover_script`, `voiceover_needed`, `voiceover_skip_reason`, `voice_mode` (VideoGen seam: `"none" | "tts_mix"`), `is_no_change`.
- `topology.py`: N17/N18 go to N20 when no voice is needed (N19 routed around); `route_after_n22` sends a no-change render to N25 (N23/N24 skipped). No-change still runs N20→N21→N22 because N25, N26, persistence and resume need the N21 artifact. Parallel groups, `RECURSION_LIMIT`, revision/rerender bounds and the N13/N25 resume path unchanged. `graph.py` / `state.py` unchanged; no new state keys, no DB migration.
- `docs/plans/razvan/campaign-graph.mmd` regenerated (+ N17→N20, N18→N20, N22→N25).
- Files: `render_gates.py` (new), `topology.py`, `scripts/check_minimal_change_routing.py` (new), `campaign-graph.mmd`.

### WP4 – N19 gate
- `media_render/voiceover_node.py` returns `{"status":"skipped","audio_action":"keep_source_audio","reason": source_audio_is_music|not_required_by_audio_plan|no_script, "message": N15 audio_plan.reason or None}` before any TTS provider setup when `voice_mode(state) == "none"`. Persisted as a normal successful artifact, no warnings.
- Removed the stale `short.saved_draft.voiceover_text` fallback. `input_node_ids` now include N03. `NodeUnavailable` only when a voiceover was needed and could not be produced.
- Files: `media_render/voiceover_node.py`, `scripts/check_voiceover_gate.py` (new).

### WP5 – Review UI
- Stage chips (N15 no_change/review_required, N19 skipped, N21/N24 passthrough, N03 lyrics_present); "Changes to the video" block on N15 (audio decision, source→localized replacement table, kept list, strategy conflicts / flagged items, end card decision); summaries for N14, N19, N21/N24.
- Video preview no longer forces 9:16, so a 720×1280 passthrough shows at its own ratio.
- Files: `frontend/src/components/campaigns/workflow/{workflow-utils.ts, stage-timeline.tsx, workflow-ui.tsx, artifact-details.tsx, video-edit-outcome.tsx (new), asset-refs.tsx}`.

## Architectural decisions to raise with Razvan
- **`topology.py` edited (graph composition)** for the minimal-change routes above, against the AGENTS.md rule that Razvan composes the graph. Status: open, for review.
- N03 output semantics change (`transcript` excludes lyrics, `speech_present` recomputed); agreed with the other session before landing.
- N23 now emits `SemanticReviewIssue`-shaped issues (fixes a pre-existing bug where every N23 issue was dropped by N24's schema validation); N24 side updated by the other session.

## Checks
- `check_minimal_change_routing.py --dry-run`: 9 scenarios + text-only route pass (singing → N20,N21,N22,N25; direct address → through N19; song with spoken intro → no N19).
- `check_voiceover_gate --dry-run`: 6 skip cases + 2 needed-voiceover cases pass; no TTS client built when skipping.
- `check_n03_speech_kinds.py --dry-run`: 39 checks pass. `check_render_review_contract.py --dry-run`: 33 checks pass.
- ruff check, ruff format --check, mypy, ty: clean on all our backend files. Frontend: `npm run lint` and `tsc --noEmit` clean.
- `scripts/lint.sh` as a whole still stops at pre-existing mypy errors in files outside this work (`ai/messages/*`, `tasks/campaign_outbox.py`, `nodes/persisted_validation.py`, `nodes/evidence_node_support.py`, `organization_knowledge/service.py`, `media_validation.py`).

## Follow-up: faithful replacements (N23 prompt v1.2)
- Product decision (user, relayed by the other session): in-place replacements are faithful translations with the same tone, never softened or neutralized (e.g. "OFFICIAL ARTIST ANNOUNCEMENT" -> "ANUNȚ OFICIAL ARTIST"; names stay).
- New `review_render_semantically/v1.2.md` (v1.1 untouched), `PROMPT_VERSION = "1.2"` in `media_analysis/review_render_semantically_node.py`: replacements judged only on match with the planned text, accuracy, fit and tone; source wording carried by a faithful translation is never claim_mismatch/cultural/brand; "unapproved claim" removed from the critical rule. `check_render_review_contract.py --dry-run` passes; ruff clean.
- The three render runs (RO `ea948a8c`, BG `d3afbf7a`, US `343c6452`) keep N23 v1.1: the worker started before the change and is not restarted mid-run (other session's decision). N23 is advisory and capped at warning by N24, so v1.1 can only add reviewer noise there. v1.2 applies from the next worker start.

## Limitations / follow-ups
- **Live N03 v1.1 not verified**: Gemini returned `provider_rate_limited` on every attempt (reel 01). Unconfirmed: that the model fills `speech_kind` and `box_2d`, and the box accuracy target ("OFFICIAL ARTIST ANNOUNCEMENT" y≈0.60, 37.5–42.4 s). The other session's deterministic `box_snap.py` corrects boxes against the frames regardless.
- Runs already past N03 keep their v1.0 N03 output (no `speech_kind`): kinds read as `unknown`; with music present they are treated as singing (no voice). Fresh runs get v1.1. Checked in Postgres for the three render runs paused at N13 (latest N03 artifact each): RO `ea948a8c` = one shout "Go!", BG `d3afbf7a` = 4 rap-lyric segments, US `343c6452` = no speech; all `music_present=true`. So the v1.0 fallback gives the correct result (no voiceover) for all three.
- Integration re-checked on the merged tree after the other session finished: all four check scripts pass, graph imports, and an N23 `replacement_defect` issue passes D's `normalize_n23_issue` as `source_text_visible` (warning), so the N24 cover-expand fires.
- Review UI checked in the in-app browser (demo account, localhost:3000) on real runs:
  - BG `d3afbf7a` N15 artifact: "Changes to the video" shows "Original audio kept" (music/singing), 2 faithful in-place replacements (epilepsy warning; "KEN CARSON ИДВА НА BEACH, PLEASE!"), "KEN CARSON" kept as artist_name, "No end card" with reason.
  - US `343c6452` (paused at N25, passthrough): N15 chip "No change needed", N21 chip "Original video (untouched)", final-review "Rendered video" block ("No changes to the video. The file was copied without re-encoding."), the 720×1280 asset previews at 252×448 (own 9:16 ratio) and plays. Real route N18 → N20 → N21 → N22 → N25 (N19, N23, N24 not run).
  - Not seen live: "Music / singing: kept" chip (runs use v1.0 N03, no `lyrics_present`) and the N19 "Voiceover not required" chip (N19 is routed around, so it never appears on these runs).
- RO `ea948a8c` and BG `d3afbf7a` ended `failed` because N17 stayed `blocked` after the single N18 revision (ad-copy issues: unsupported "discounted", CTA domain, wording). Pre-existing route rule; N17 is the other session's node; reported to them.
- No subtitles for untranslated dialogue yet (plan D7 / C6).
- VideoGen integration postponed; seam is `render_gates.voice_mode`.
