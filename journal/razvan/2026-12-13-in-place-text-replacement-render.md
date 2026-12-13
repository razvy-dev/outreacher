# 2026-12-13 — In-place text replacement render (N20/N21/N24 + N16 checks)

Contributor: razvan (render agent). Task: minimal-change localization render —
"the video must differ as little as possible from the original; only
source-country elements (text) change". Contract `EditScene.text_replacements`
was added by the lead in `artifacts.py` (not touched here).

## What changed
- `media_render/font_metrics.py` (new): stdlib TrueType reader (head/hhea/hmtx/
  cmap 4/12) for the pinned DejaVu Sans Bold. Pillow/fontTools are not installed;
  adding a dependency was avoided (lockfile = shared decision). Spot-checked
  advances (space 713, A 1585, ă 1382 per 2048 em) — they match the earlier
  unverified table, which was not reused.
- `media_render/replacements.py` (new): deterministic cover/fit layout.
  - Cover = OCR box + 4 px bleed per side (`COVER_BLEED_PX`), fully opaque
    `drawbox t=fill`.
  - Fill = per-channel median of a 6 px ring just outside the box in the source
    frame at the middle of the replacement window (the start frame is often a
    cut/cross-fade), scaled/padded exactly like the render;
    fallback `#101010`. Text white/black by luma (> 150 → black).
  - Fit: padding 4 % w / 8 % h (min 3 px); font from min(96, inner_h/line_h)
    down to 26 px (legible minimum at 1080 w); greedy wrap with real advances,
    explicit `\n` kept. If nothing fits: grow width first (1.1…1.5x, centred,
    clamped inside canvas), then height (1.5w × 1.1…1.5h). Last resort 20 px
    floor in the 1.5x box with `font_below_legible_minimum`; otherwise
    `text_replacement_unfittable`. Text never overflows.
  - `check_replacements()` = same algorithm without a frame, used by N20.
- `media_render/compiler.py` (`edl-ffmpeg-compiler-v2`):
  - replacements drawn before caption cues, enabled `gte(t,s)*lt(t,e)` on the
    output timeline (scene-relative times + scene offset).
  - Passthrough: all scenes `keep`, same source, contiguous from 0, ending within
    150 ms of the source duration, effective audio keep, no cues/overlays/
    replacements, and source is MP4/MOV + h264 + AAC (or no audio) →
    `ffmpeg -c copy -movflags +faststart` re-mux, source dimensions kept,
    `passthrough=true`. Otherwise falls through.
  - Full-source keep with text/captions: single input, one video re-encode to
    the 1080x1920 contract, `-c:a copy` when source audio is AAC
    (`audio_copied=true`), else AAC 48 k encode.
  - `decide_scene_audio`: an all-`keep` plan (no scene asks replace_voiceover/
    mix_approved/mute) never mixes a voiceover — music stays untouched.
  - `CompiledRender` gains `passthrough`, `audio_copied`, `text_replacements`
    (placed boxes, fill, font px, lines, grown flags); `render_payload` exposes them.
- `media_render/align_node.py` (N20): no voiceover fitting/warnings when no VO
  was requested (reason `not_requested`); replacement findings
  (out_of_scene/unfittable critical; clipped, reading speed > 25 cps, box grown,
  small font warnings); payload `text_replacements`; label adapted.
- `media_render/resolve_node.py` (N24): N23 issues with codes text_collision /
  text_leakage / source_text_leakage / source_text_visible /
  original_text_visible / text_overlap whose timestamp overlaps a rendered
  replacement (±250 ms; all replacements if no timestamp) → single recompile
  with that replacement's box grown 1.15x (`replacement_expand`). Copy never
  changed; cover is already 100 % opaque.
- `media_render/render_service.py`: `replacement_expand` pass-through + metadata.
- `media_validation.py` N16: new `text_replacements` check (box in canvas,
  window inside scene, non-empty text) → blockers; no font-service gate for
  replacements. N22 placement logic untouched.
- `scripts/smoke_media_render.py`: `--edl-json` (scenes rebound to the Short's
  asset) and `--no-voiceover`; prints passthrough/audio_copied/replacements.
- Fixtures: `scripts/fixtures/edl-reel01-ro-text-replace-v1.json`,
  `scripts/fixtures/edl-reel01-passthrough-v1.json`.

## Checks
- ruff check/format + mypy clean on media_render/* and the smoke script;
  media_validation.py has the same 5 pre-existing mypy errors.
- Dry-run smoke (legacy multi-scene caption EDL) still renders 19 s.
- Live Reel 01 (campaign 656a1ee3…, short 6a405fdf…, source 720x1280 h264 /
  AAC 44.1 k, 42.606 s):
  - Replace EDL (2 keep scenes, POV line + 2 poster lines): N21 1080x1920,
    42 606 ms, audio packets MD5 identical to source (a411e4ba…), drift 6 ms,
    N22 passed. Frames `output/pipeline/frames/replace-{2,20,39}.jpg`,
    `replace-20-pov.png`, `replace-41-poster.png`: English hidden, Romanian
    inside boxes, KEN CARSON and logo untouched. First pass leaked POV
    descenders under the tight box → added bleed + taller fixture box.
  - Passthrough EDL: `passthrough=true`, 720x1280, video and audio packet MD5
    identical to source, N22 passed (drift 73 ms is in the source).
  - Smoke-created Asset rows + S3 objects deleted by the script's cleanup.

## Decision raised to Razvan
- `decide_scene_audio`: a plan where no scene asks for replace_voiceover /
  mix_approved / mute now keeps source audio even when a voiceover exists
  (previously such plans mixed a ducked VO). Plans that ask for any of those
  behave as before (the default smoke EDL has a `mute` scene, so it still mixes).
  N15's meaning of `audio_action="keep"` is now literal. Needs lead sign-off.
- N16 blocks `end_ms > scene duration`; N20 would only clip-warn, so N20's
  clip warning will not fire in the full graph.
- `media_render/voiceover_node.py` (N19) not touched (owned by another session).

## Open risks / handoffs
- Poster window: real poster runs ~37.5 s (cut) to ~42.4 s (fade to black),
  not N03's 37.8-41.8 s; fixture uses 7500-12400 ms in scene 2. The poster
  slowly zooms and fades, so static boxes are imperfect at the tail: at ~41.9 s
  faint English shows just below the "ANUNȚ OFICIAL ARTIST" box, and at ~42.3 s
  the boxes sit over a near-black frame (`output/pipeline/frames/replace-poster-edges.png`).
  N15 can split one region into consecutive replacements with shifted boxes; a
  keyframed/tracked box is a future contract change.
- N03 OCR boxes for the poster were off by ~0.07 in y (fixture says 0.68 for
  "OFFICIAL ARTIST ANNOUNCEMENT", real ≈ 0.60); used blindly they would cover
  "KEN CARSON". N15 / N03 owners: boxes need frame verification or N23 review.
- Passthrough keeps the source resolution (not 1080x1920) by design; audio copy
  keeps 44.1 kHz. N22 accepted both; any downstream that assumes the 1080x1920 /
  48 kHz contract must read `render.passthrough` / `render.audio_copied`.
- Fill is sampled once at the replacement start; on moving backgrounds the
  opaque patch is visible as a flat box (by design: opaque > leakage).
- `COMPILER_VERSION` -> v2 and `MEDIA_RENDER_SERVICE_VERSION` -> v2 (payload shapes changed).
- N16 replacement check verified by type/lint only, not run live.

---

## Follow-up (same day): box snap, contract C4/C7/X10-X12, real-N15 integration

### Architecture decision: deterministic box snap (new infrastructure)
`media_render/box_snap.py` (`box-snap-v1`), called by `render_service.render_edl`
before compiling (N21 and N24). Stdlib only; numpy is not a dependency.
- Analysis frame: grey, canvas geometry at 1/2 scale (540x960), decoded with
  ffmpeg at the window midpoint; binary vertical-stroke edges (|dI/dx| > 30),
  integral image limited to the searched rows.
- Group offset: the replacement plus the OCR items (sibling replacements and
  KEEP decisions) whose windows match within 600 ms (read from the same frame
  and sharing its error). One common (dx, dy) in ±0.10 y / ±0.05 x (2 px
  step) maximises their mean inside edge density. It must beat the raw
  placement by 5 % + 0.005. The large kept text (KEN CARSON) anchors the small
  lines.
- A box takes the group offset only if its own density improves, or if its raw
  box would sit on moved KEEP text. Otherwise it stays exactly as N15 drew it.
- Refinement (only for moved boxes): ±0.015 around the offset, width scale
  1.0/1.15, height scale 0.5-1.15, scored by band score (inside minus the denser
  band above/below). Must gain ≥ 0.02 and must not overlap KEEP boxes moved by
  the offset (0.005 tolerance).
- Never-expose guard: the new box must contain ≥ 98 % of the stroke edges in
  old ∪ new box (KEEP areas excluded), else the next candidate, else the
  group-offset box, else raw (`snap_would_expose_text_kept_original`).
- Confidence: density inside < 0.04 → keep original + `snap_low_confidence_kept_original`.
- Window: frames every 100 ms within ±1 s of start and end. Text counts as
  present while density ≥ 0.35 × midpoint density. New start = first present -
  100 ms, end = last present + 200 ms. Snaps to the scene edge within 200 ms;
  clamped to the scene.
- KEEP regions come from N15 `edit_rules.on_screen_decisions` (keep) plus
  `strategy_conflicts` (kept_flagged_for_review). Items that are also a `change`
  decision are excluded, because N15 flags the POV and OFFICIAL lines as conflicts
  while replacing them.
- Records go to `render.box_snaps`: dx, dy, scale, window deltas, scores, boxes
  before/after, warnings. Snap warnings are added to the node warnings.

### Contract items
- C7 / N19 skipped or absent: N20 plans no VO and gives no "voiceover
  unavailable" warning. N14 `voiceover_required=false` is honoured. X12: `mute`
  is no longer a narration request in N20.
- N16: an N15 `status=no_change` payload passes (`ready`). Replacement boxes
  outside the safe zone give an advisory warning check (`text_replacement_safe_zone`),
  never a blocker.
- X10 / N22: on a passthrough render, placement aspect/duration mismatches become
  warnings (check status `warning`). Also fixed 3 existing mypy errors there
  (7/5 → 2).
- X11: `render.reencoded_without_changes` is set when a no-change plan cannot be
  stream-copied.
- C4 / N24: `normalize_n23_issue` accepts the C4 shape and the rich shape
  (category → code, major/minor → warning/info, float confidence → bucket,
  `time_ms` → `frame_timestamp_ms`) and never lets N23 be critical.
  `REPLACEMENT_FIX_CODES = {source_text_visible, source_language_leakage}`.
- Smoke script: `--edl-json` accepts a full N15 payload (keeps `edit_rules`) and
  binds the plan to the fake N11 "smoke-v1" with a y≥0.15 safe zone.
  `--no-voiceover` leaves N19 absent. VO mode sets `voiceover_required=true` in
  N14 and N15 `edit_rules.audio_plan`. N16 preflight is printed.

### Integration smoke (real N15 from `smoke_creative_nodes.py --fixture reel01 --live`)
N15 payloads captured through a temporary wrapper, since the creative smoke has
in-memory persistence. The wrapper was deleted afterwards.
- RO: N15 `review_required`, one keep scene 0-42606, 3 replacements with raw
  N03+0.01 boxes. N18's revised EDL is identical.
  - Snap: POV unchanged (0.16/0.14/0.67/0.07). "ANUNȚ OFICIAL" 0.33/0.67/0.34/0.04 →
    0.306/0.597/0.34/0.02 (dy -0.083). CTA 0.37/0.79/0.26/0.05 → 0.368/0.739/0.26/0.0325
    (dy -0.059). Poster windows 37.8-41.8 → 37.4-42.0 s.
  - N16 ready; the y=0.14 POV box gives an advisory warning only. N22 passed.
    Audio packets MD5 identical. Duration 42.606 s.
  - Frames: `output/pipeline/frames/int-ro-{2,20,38.5,41.5}.jpg`, `int-ro-poster.png`.
    English hidden, KEN CARSON and logo intact.
- BG: same boxes and snap. Cyrillic renders correctly in DejaVu Sans Bold
  (`int-bg-*.jpg`, `int-bg-pov.png`, `int-bg-poster.png`). N16 ready, N22 passed.
- no_change N15 payload → passthrough 720x1280, N16 ready, N22 passed.
- All smoke Asset rows and S3 objects were deleted by the script. Temp probe
  files were removed.

### Notes for creative (not edited)
- No EDL field problems: windows inside the scene, boxes in canvas.
- `strategy_conflicts` lists items that are also replaced (action
  `kept_flagged_for_review` on ocr-1/ocr-3); consumers must not read that as kept.
- BG POV copy reads oddly ("POV: юли 2027 е и Beach, Please! превзема NIBIRU").
