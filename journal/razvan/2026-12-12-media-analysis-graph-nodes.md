# Media analysis graph nodes (N02, N03, N23)

- **Contributor**: `razvan`
- **Task**: Composed-graph wrappers for roadmap N02 (inspect source media), N03 (transcribe + OCR), N23 (semantic render review) on the `runtime.py` contract (`CampaignGraphDeps`, `build_<name>_graph_node(deps)`).

## What changed and why

New package `backend/app/infrastructure/workflows/campaign_generation/media_analysis/`:

- `gemini_media_service.py`: `GeminiMediaAnalysisService`, a separately named provider service (the shared `AIClient` has no media parts). One local MP4 plus a versioned prompt goes to Gemini (`google-genai`). Files up to 18 MB are sent inline; larger files use the Files API with an ACTIVE poll and delete afterwards. It requests JSON through `response_json_schema`, validates with Pydantic and retries once on invalid or truncated JSON. Bounds: per-call `asyncio.wait_for` plus an HTTP timeout of 240s, max output 32k tokens, `thinking_level=low`, temperature 0, and video size of 200 MB or less. Usage records prompt, candidate, thought and total tokens, call count, elapsed time and finish reasons. Errors map to safe codes (`provider_rate_limited`, `provider_auth_failed`, `provider_timeout`, `provider_invalid_json`, `provider_output_truncated`, ...) and never carry provider text.
- `contracts.py`: loose wire models (accepted by the provider schema) plus normalizers into strict persisted models. N03 reuses Alex's `SpeechSpan`/`TextBox`/`TranscriptOcrResult` as the payload core. N23 defines `RenderReviewIssue`/`NormalizedRenderReview`. Invalid items are dropped and counted, boxes are clamped to the frame, and timestamps are clamped to duration.
- `node_support.py`: org-scoped `Asset` lookups, `save_success`, `save_unavailable` and `save_failure`. `save_failure` rolls back, persists an `unavailable` artifact and **then** calls `fail_attempt`. `save_artifact` marks the attempt succeeded, so this order keeps the failure plus `output_artifact_ids`. If even that persistence fails, it returns `stage_errors`.
- `service_factory.py`: media model = `deps.ai_model` when `ai_provider == "gemini"`, else `gemini-3.5-flash`. No key gives `None`, and the node persists `unavailable/provider_unavailable`.
- `inspect_source_media_node.py`: `build_inspect_source_media_graph_node` (N02).
- `transcribe_and_ocr_node.py`: `build_transcribe_and_ocr_graph_node` (N03).
- `review_render_semantically_node.py`: `build_review_render_semantically_graph_node` (N23).
- Prompts: `backend/app/infrastructure/ai/prompts/campaign_generation/transcribe_and_ocr/v1.0.md`, `.../review_render_semantically/v1.0.md`.
- Script: `backend/scripts/smoke_media_analysis.py` (`--dry-run` / `--live`).

### Payloads (exact `node_outputs[node]`)

- **N02** `{status:"completed", source_short_id, source_asset_id, checksum, metadata (MediaProbe JSON), duration_ms, width, height, fps, has_audio, scene_candidates[{start_ms,end_ms,representative_frame_ms,score}], representative_timestamps_ms[], scene_detection{method,threshold}, warnings[]}`. A text-only run gives `{status:"unavailable", reason:"no_source_media"}`. `checksum` = the Asset checksum (sha256), or the sha256 of the downloaded file when no asset row exists. Attempt provider is `ffmpeg`.
- **N03** `{status:"completed", source_short_id, source_asset_id, checksum, transcript[SpeechSpan], on_screen_text[TextBox x/y/width/height 0–1], low_confidence_spans[SpeechSpan], detected_language, warnings[], speech_segments[{start_ms,end_ms,text,language,confidence,unintelligible,needs_review}], speech_present, music_present, low_confidence_threshold:0.65, provider, model_version, prompt_id, prompt_version}`. Unintelligible spans or confidence below 0.65 give `needs_review` and land in `low_confidence_spans`.
- **N23** `{status:"issues_found"|"review_required", observed_language, summary, issues[{time_ms,end_ms,severity:critical|major|minor,category:source_language_leakage|caption_error|claim_mismatch|brand|cultural|visual|audio,description,evidence,recommended_action,confidence 0–1}], warnings[], advisory_only:true, render_node, render_asset_id, render_checksum, issue_counts{critical,major,minor}, provider, model_version, prompt_id, prompt_version}`. The render is `N24.video` if present, else `N21.video`. No render gives `unavailable/no_render`. A missing asset gives `unavailable/render_asset_not_found` plus a failed attempt.
- Failure payloads: `{status:"unavailable", reason:<safe code>, ...source/render refs}`.

### Persistence / idempotency

- `input_hash` covers node, service version, model, prompt hash and source Short id/checksum. N23 also covers the render asset/checksum, N14/N15 payload hashes and the target country/language. `input_artifact_ids` = upstream N02 (N03) or N24/N21/N14/N15 (N23).
- The attempt records provider, model, `prompt_id` as `<id>@v<version>` (same convention as `research_node_runtime`), prompt sha256 and usage. No `current_stage` writes. Logs carry only error codes, never transcripts or keys.

## Contract findings in Alex's functions (not modified)

- N02 `inspect_source_media()` fits and is used as-is. Scene `score` is a constant 0.5 placeholder (documented in its docstring).
- N03 `transcribe_and_ocr()` does not fit a single multimodal call: it needs an audio-bytes STT port plus per-frame OCR and an injected frame extractor. It is bypassed, and its output models are reused. Bug: `_speech_spans()` never copies segment confidence, so `low_confidence_spans` is always empty through that path. The `callable(frame_extractor)` check also runs only after the paid STT call.
- N23 `review_render_semantically()` is frame-sample based and erases issue locations that are not at sampled frames. Its severities are `critical/warning/info` and it has no category, which conflicts with the required whole-video, time-located `critical/major/minor` + category contract. It is not used. Its rule that no issues means `review_required` (never `clear`) is kept. In Alex's status ternary the `review_required` branch is unreachable, but the post-override hides that.

## Checks

- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`, `uv run ty check` on the package and script: all pass.
- `uv run python -m scripts.smoke_media_analysis --dry-run`: N02/N03/N23 persist `unavailable` (`no_source_media`, `no_source_media`, `no_render`), and the attempts succeed. The normalizers drop invalid items (`end<start`, bad severity/category), clamp an overflowing box (x=0.9,width=0.4 becomes width 0.1) and flag the unintelligible span as low confidence. A second fixture state (Short + N21 render, no Gemini key) persists `unavailable/provider_unavailable` for N03/N23 with no I/O. The fake persistence runs `canonical_hash(payload)` like production.
- Live (`--live --campaign-id 4eeaeb20-… --short-id 40a01c2e-…`, Reel 01, 8.4 MB):
  - With the configured model (`settings`: `AI_PROVIDER=gemini`, `AI_MODEL=gemini-3.5-flash`; the 429 quota message names metric model `gemini-3.6-flash`): N02 completed in 2.5s (42,606 ms, 720x1280 @30fps, audio, 4 scenes, asset id and checksum matched the DB row). N03 and N23 failed with `provider_rate_limited`: the free-tier quota is 20 requests/day per model and was already exhausted by parallel agents. The failure path persisted `unavailable` artifacts plus failed attempts as designed.
  - Re-run with `--model gemini-3.7-flash`, which has its own quota on the same key. The configured 3.5 quota was exhausted, and the script's `--model` override sets `ai_provider=gemini`. Exit 0, 3 attempts, 3 fake artifacts, no DB rows.
    - **N02** completed: 42,606 ms, 720x1280 @30fps, audio present, 4 scene candidates, `source_asset_id` and `checksum` matched the DB asset.
    - **N03** completed in 56.1s: one Gemini call (finish STOP), 4,761 input + 1,109 output tokens (5,870 total). Detected language `en` (English rap vocals over the festival track), 5 speech segments, 6 on-screen text items, 0 low-confidence spans, speech and music both present.
    - **N23** completed against the SOURCE video as a stand-in render, with stand-in N14/N15 expecting German. One Gemini call (finish STOP), 4,790 input + 416 output tokens (5,206 total), 36.7s of model time. Status `issues_found`, observed language `en`, 1 critical / 1 major / 1 minor issue in categories `source_language_leakage`, `claim_mismatch` and `visual`. These are expected, because the stand-in render is the untranslated source. `advisory_only=true`.
    - Wall time per node was dominated by storage downloads in this run: N02 336s and N23 351s for an 8.4 MB object. The first run downloaded it in about 2s, while another agent's render smoke was running concurrently. This is environmental, but downloads have no timeout of our own (`ensure_local_source`/`IStorageService`).

## Limitations / handoffs

- **The configured model path currently returns 429.** It has not been verified end to end: all live Gemini successes used the `gemini-3.7-flash` override. Until the quota or plan changes, N03/N23 in the real graph will persist `unavailable/provider_rate_limited`.

- Not wired into `graph.py` (Razvan composition step). Factories accept an optional `service=` kwarg for injection; the default signature matches the runtime contract.
- The Gemini free tier (20 req/day/model) is a real bottleneck: every N03/N23 run costs 1–2 requests. No budget reservation (`reserve_budget`) is made yet. This should be added at composition time alongside the other model nodes.
- N03 relies on the model for timestamps/boxes (no frame-accurate OCR). Values are self-reported confidences. N23 is advisory only.
- The video is sent at default media resolution. Long sources (>18 MB) use the Files API path, which the live smoke did not exercise.
- Startup `git fetch` was not run (instructions for this task: no git state changes).
