# Media render graph nodes N19, N20, N21, N24 (composed-graph factories)

- Contributor: razvan
- Task: composed-graph wrappers for N19 (voiceover), N20 (audio/caption alignment), N21 (EDL compile), N24 (bounded render fixes) per `runtime.py` contract.

## What changed
New package `backend/app/infrastructure/workflows/campaign_generation/media_render/`:

| File | Purpose |
|---|---|
| `common.py` | `run_media_node` (begin_attempt -> save_artifact; `NodeUnavailable` -> `unavailable` artifact on the same attempt; other errors -> `fail_attempt` and then a **new** attempt persisting `{"status":"unavailable","reason":<code>,"failed_attempt_id"}`). Also covers EDL reading, the N11 safe zone, focus-source resolution, and private Asset upload. |
| `captions.py` | Pure caption layout: cues on the output timeline, wrapping, font fitting, safe-zone clamp, reading speed (chars/s) and overlap/out-of-bounds/gap issues. |
| `compiler.py` | `FfmpegEdlCompiler`, the controlled FFmpeg service. Argument arrays only, a per-job dir under `deps.work_dir`, `drawtext textfile= expansion=none`, a path whitelist regex, `-threads 2` / `-filter_complex_threads 2`, a timeout that kills the process, and output 1080x1920 H.264 yuv420p 30 fps + AAC 48k stereo with `+faststart`. Every segment always has audio (`anullsrc` for mute/no-audio). |
| `render_service.py` | EDL -> compile -> S3 + `Asset` (VIDEO, READY, sha256, `organizations/{org}/assets/...`). Shared by N21 and N24. |
| `voiceover_node.py` | `build_generate_voiceover_graph_node` (N19) |
| `align_node.py` | `build_align_audio_and_captions_graph_node` (N20) |
| `compile_node.py` | `build_compile_video_graph_node` (N21) |
| `resolve_node.py` | `build_resolve_render_issues_graph_node` (N24) |

Smoke script: `backend/scripts/smoke_media_render.py` (`--dry-run` uses a lavfi source with no DB/S3; `--live` uses in-memory workflow persistence with a real DB session, S3 and FFmpeg, plus N22; `--stop-after N19|N20`).

## Payload keys
- **N19**
  - On failure: `{"status":"unavailable","reason":"tts_not_configured"|"tts_provider_unauthorized"|"tts_provider_failed"|"no_approved_script"|"target_language_unknown","audio_action":"keep_source_audio",provider,model}`.
  - On success: `{"status":"succeeded","audio_action":"replace_voiceover","audio":{asset_id,checksum,mime},"voiceover":<VoiceoverResult>}`.
  - Script source, in order: N18/N14 `voiceover_script|voiceover_text`, then `state.short_drafts[focus]`, then `focus_short.saved_draft`.
- **N20**
  - `status`: `ready_source_audio_captions` | `ready_voiceover_captions` | `blocked`.
  - `audio_plan`: `{mode, label, voiceover_asset_id, voiceover_unavailable_reason, fallback_scene_indices, scene_audio_actions}`.
  - Also: `captions` [`{start_ms,end_ms,text,box,kind,scene_index,reading_speed_cps}`], `caption_plan` (full layout), `output_duration_ms`, `issues`, `warnings`.
- **N21**
  - Fields: `status:"rendered"`, top-level **`video_asset_id`** (N22 reads this key, not `video.asset_id`), `video:{asset_id,checksum,mime,duration_ms,width,height}`, `source_asset_id`, `render{compiler_version,options,metadata,audio_video_drift_ms,scene_order,cues_burned}`, `caption_style`, `audio_decisions`, `layout_warnings`.
  - The MP4 ref also goes in `save_artifact(assets=[...])`.
- **N24**
  - `no_changes`: includes `video_asset_id` and `video` from N21.
  - `rerendered`: a new `video_asset_id`/`video` plus `fixes` (Alex's `RenderIssueFix`) and `superseded_video_asset_id`.
  - `blocked`: includes `unresolved` and **no** `video_asset_id`.
  - Every status includes `attempts:{recompile_count,max_recompiles:1}`. The recompile count is read from the prior N24 payload.

## EDL operations
- Supported: keep, trim, reorder (scenes play in `output_start_ms` order and are cut by `source_in/out_ms`), caption and overlay (burned at `overlay_box`, clamped to the N11 safe zone or the default safe zone), end_card (source range with gblur and 55% darkening, CTA from `overlay_text` or `approved_cta`).
- Audio: keep, mute, `replace_voiceover`/`mix_approved` (only with an approved voiceover; otherwise the source is kept and labelled as a fallback).
- Rejected with actionable reasons (`unavailable`/`unsupported_edit_operation` + `problems`):
  - mask and crop
  - `audio_action:"unknown"`
  - timeline gaps or overlaps
  - `end_card_asset_id` (brand-asset end cards are not implemented)
  - scenes whose `source_asset_id` is not the focus Short's asset (`edl_source_not_focus_short`)

## Reuse of Alex's functions and deviations (no edits to Alex's files)
- N19 calls `generate_voiceover` unchanged. A recording synthesizer wrapper classifies `SpeechResult.error.kind` (`auth` maps to `tts_provider_unauthorized`).
- N20, N21 and N24 reuse `AudioAlignmentIssue`, `CompiledVideoMetadata`, `SAFE_FIX_CODES`, `RenderIssueFix` and `SemanticReviewIssue`. Alex's orchestration functions are not called, for these reasons:
  - `align_audio_and_captions` and `compile_video` take `VideoEditPlan`/`ValidatedVideoEditPlan`, not the shared `EditDecisionList`.
  - `align_audio_and_captions` returns no captions without a voiceover.
  - `compile_video` requires the encoded duration to equal the plan duration to the millisecond.
  - `resolve_render_issues` expects a `SemanticReviewResult`, while N22 emits free-text critical issues.
- N24 maps N22 drift and drift-unmeasurable issues to `deterministic_audio_trim`. Every other N22 critical issue is unresolved and leads to `blocked`.

## Decisions raised to the graph owner (open)
1. **Failure bookkeeping.** `fail_attempt`, then a second attempt that saves the `unavailable` artifact, so the failed attempt is preserved.
2. **No AUDIO `AssetKind`.** Voiceover audio is stored as `MUSIC`. Consider adding `AUDIO` (needs a migration).
3. **N16 text-measurement gap.** N16 still blocks every EDL with caption/overlay scenes ("font and text-measurement service not configured"). `media_render.captions.build_caption_plan` is effectively that service (DejaVu Sans Bold at `/usr/share/fonts/truetype/dejavu/`, conservative 0.64 em width estimate because PIL/fontTools are not installed). N16 should call it. `media_validation.py` was not edited.
4. **Brand-asset end cards** and mask/crop are not implemented.
5. **`merge_node_maps` rejects a second, different write to `N24`.** `_prior_recompiles` can only see an earlier N24 if composition gives a re-entered N24 a new key or reducer. Today the one-recompile limit is enforced per invocation.
6. **N21 does not refuse a `blocked` N16.** N21 lists N16 as an input but does not refuse when N16 is `blocked`; routing must gate N21 on N16/N18.

## Checks
- `ruff format`, `ruff check` and `mypy` on the package and the smoke script: clean.
- `--dry-run`: 19.000 s, 1080x1920 h264, AAC 48k stereo, drift 0 ms.
- `--live` (campaign 4eeaeb20…, Short "Reel 06", source 720x1280 26.4 s with AAC):
  - N19 `unavailable/no_approved_script` (first run had no script).
  - N20 `ready_source_audio_captions`: 3 cues (BG hook 13.7 cps, EN 4.3 cps, BG/EN end card), no issues.
  - N21 `rendered`, 19000 ms 1080x1920, drift 0 ms.
  - N22 via `CampaignMediaValidationService.validate_render_technically`: **passed** (decode, stream, mime, black/freeze, placement 0.5625 / 19000 ms against the hand-written N11, drift 0 ms).
  - N24 `no_changes` with `recompile_count` 0.
  - ffprobe of the output: duration 19.000 s, h264 1080x1920, aac 48000 Hz 2 ch, 8,263,709 bytes.
  - The MP4 was kept at `output/pipeline/smoke-render.mp4`; a frame strip was checked visually.
- `--live --stop-after N19` with a fixture script: `unavailable/tts_provider_unauthorized` (ElevenLabs 401), 0.9 s.
- Inline checks (not committed): mask, unknown audio and timeline gap were rejected with actionable messages; overflow and reading-speed issues were flagged; N24 classified drift and overlap as fixable and aspect and critical semantic issues as unresolved.
- N24 branch check (render stubbed, in-memory persistence, no S3):
  - overlap warning -> `rerendered` with a new `video_asset_id`, `recompile_count` 1;
  - overlap + critical semantic issue -> `blocked` with no `video_asset_id`;
  - drift still above `CAMPAIGN_AV_DRIFT_TOLERANCE_MS` after the recompile -> fix marked `unresolved`, `blocked`;
  - prior `recompile_count` 1 -> `blocked`, no recompile.
  - N24 now verifies each fix after the recompile: overflow is re-measured and drift is checked against the tolerance before a fix is marked `fixed_deterministically`.
- `ty check` on the package and the script: clean.
- Code changed after the live render, so neither change was in that run; mypy, ty and ruff passed on the final code:
  - `resolve_focus_source` and `download_owned_asset` now commit after their SELECT, so the session is not left `idle in transaction` during S3/FFmpeg work (seen during the live run);
  - the N24 per-fix verification described above.
- Temporary media copies in the container's `/tmp` were removed.
- Cleanup: the smoke's only uploaded render (asset `e4f0d3a9-e632-4842-85ea-dd8dc7de4119`) had its Asset row and S3 object deleted. The N19 runs uploaded nothing.

## Limitations
- The N24 recompile path (style 0.85x, safe-zone inset +0.02) was not exercised live; S3 was very slow (about 4 min per transfer) during the run.
- No forced aligner: voiceover captions use scene intervals.
- Text width is estimated, not measured.
- The source footage already contains burned-in source-language text that the EDL cannot mask yet.
