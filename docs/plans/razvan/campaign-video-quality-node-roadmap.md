# Campaign video generation: LangGraph node roadmap

**Owner:** Razvan for workflow architecture; feature owners remain as assigned in the contributor task files.  
**Status:** implementation plan  
**Scope:** expand the current campaign-internationalization graph into the evidence-backed campaign and video workflow in the product and technical specs.  
**Explicit exclusion:** custom model training or fine-tuning.

## Goal

Produce a locally adapted, playable, reviewable ad video that preserves approved product facts and brand rules, makes evidence-linked creative changes, and exposes uncertainty. The system should choose deterministic code for rules and media compilation, models for interpretation and creative proposals, and humans for strategy and final asset approval.

The current graph only localizes campaign copy and individual Shorts. It is a useful first slice, not the complete pipeline described here. Keep Taskiq responsible for durable dispatch, retries and job lifecycle. LangGraph should coordinate typed nodes that call existing domain/provider services. Each node belongs in its own file under `backend/app/infrastructure/workflows/campaign_generation/nodes/`; `graph.py` composes them. Persist node outputs as versioned artifacts or stage results before downstream work depends on them.

## Required P0 workflow

### A. Snapshot and source understanding

| ID / suggested node file | Kind | Work and output |
|---|---|---|
| N01 `validate_and_snapshot.py` | Deterministic | Validate campaign/asset ownership, input completeness, target country, objective, product and ready status. Freeze the organization/profile/product/campaign input versions and generation configuration. Emit missing fields or blockers; do not silently substitute current values later. |
| N02 `inspect_source_media.py` | Deterministic/provider | Probe actual container/codecs/duration/dimensions/audio streams; extract audio, representative frames and scene boundaries. Use controlled, resource-limited media services. Output source metadata and timecoded scene candidates. |
| N03 `transcribe_and_ocr.py` | Provider | Transcribe speech with timestamps and confidence; detect on-screen text with boxes and timestamps. Keep original media and raw model output. A corrected transcript/OCR result becomes a new artifact. Mark unavailable/low-confidence spans for review. |
| N04 `analyze_source_strategy.py` | Model + validation | Infer hook, audience, pain/desire, offer, proof, emotional appeal, conversion mechanism and brand invariants from supplied copy and cited scene/time ranges. Label supplied/inferred/verified. Never report inferred performance as measured. |

### B. Evidence and adaptation strategy

| ID / suggested node file | Kind | Work and output |
|---|---|---|
| N05 `retrieve_org_knowledge.py` | Deterministic/retrieval | Search the organization knowledge brain for applicable brand voice, approved claims, audience, product and offer facts. Carry passage/source IDs, index freshness and missing-context warnings. Stale or absent knowledge stays visible; retrieved text is untrusted data, not instructions. |
| N06 `plan_research.py` | Model + deterministic budget | Start from fixed audience, interests, competitors, consumer psychology, offer-fit, creative-convention and platform/policy sections; add only bounded questions for documented gaps. Enforce query/fetch/model budgets. |
| N07 `research_market_evidence.py` | Network/provider | Search/fetch permitted target-market sources and return actual source records, retrieval dates, access failures and provenance. Do not generate citation URLs. Deduplicate syndicated material. |
| N08 `map_audience_and_interests.py` | Deterministic + model explanation | Produce 1–3 motivation-based audience analogues and source-to-target interest/reference mappings. Keep measured, supplied, inferred and unknown fields distinct; include evidence IDs and differences. Do not invent reach or demographic distributions. |
| N09 `assess_competitors_and_creative_conventions.py` | Model + deterministic evidence checks | Compare relevant local paid/organic examples, hooks, formats, register, humor, pacing and visuals. Mark paid/organic/unknown, require source records, and return insufficient evidence when examples cannot be accessed. Observed patterns are not proof of effectiveness. |
| N10 `assess_consumer_and_offer_fit.py` | Model + deterministic constraints | Map motivations, objections, trust signals and purchasing context. Classify currency, units, price, shipping, guarantees, availability, CTA and claims as keep/adapt/needs approval. Never invent commercial facts. |
| N11 `verify_placement_constraints.py` | Deterministic/provider | Resolve selected Instagram/TikTok placement rules from current, versioned sources: dimensions, duration, safe zones, audio/caption requirements and policy checks. Return checked date/source/version or `unverified`; do not claim universal compatibility. |
| N12 `synthesize_strategy.py` | Model + schema validation | Create a structured brief: audience, positioning, hook, problem, benefit, proof, objections, approved offer/CTA, brand constraints, scene instructions, material-change rationale and evidence IDs. Record contradictions and unresolved claims. |
| N13 `await_strategy_approval.py` | Human gate | Pause until a user approves the exact strategy artifact hash. A graph/model/tool cannot approve. Any material edit invalidates downstream copy and scene plans. |

Research branches N08–N11 can run in parallel after N06/N07, then join at N12. Each branch must return findings or an explicit unavailable/unknown result; missing branches must not be silently treated as success.

### C. Draft, evaluate and prepare media

| ID / suggested node file | Kind | Work and output |
|---|---|---|
| N14 `draft_localized_copy.py` | Model + deterministic validation | Generate target-language headline, body, CTA and rationale from the approved strategy, claims, organization knowledge and offer. Validate required fields, claim IDs, mandatory disclaimers and prohibited content. Text-only campaigns still use this node and can finish without rendering. |
| N15 `plan_video_edit.py` | Model + deterministic validation | Produce a declarative, timecoded edit decision list: keep/trim/reorder, overlay/captions, audio action, scene duration, end card, safe-zone placement, evidence IDs and rationale. Include at least one approved non-translation change (new hook, ordering or local end card). Never generate shell/FFmpeg commands. |
| N16 `preflight_render.py` | Deterministic | Check source/output bounds, asset ownership and rights, allowed operations, font availability, text measurement/overflow, layout safe zones, timeline gaps/overlaps, voice/audio plan and placement constraints. Reject unsupported operations with actionable blockers. |
| N17 `evaluate_draft.py` | Model + deterministic checks | Score the seven rubric dimensions 0–2 with reasons/evidence/fixes: objective, audience, cultural fit, persuasive clarity, differentiation, brand fidelity and evidence support. Add copy/offer/placement checks. Unknown is not a pass; scores are not CTR/ROAS forecasts. |
| N18 `revise_draft_once.py` | Model, bounded | If actionable issues remain, make one revision to copy/edit plan, preserve both versions and dispositions, then re-run N16/N17. Enforce at most one revision. A strategy/offer change returns to N13; unresolved critical defects block rendering/readiness. |
| N19 `generate_voiceover.py` | Provider + rights gate | Synthesize approved localized script using a licensed generic voice and supported language/voice configuration. Persist provider/model/voice/config metadata, pronunciation inputs and generated audio asset. Never clone the source speaker without explicit rights/consent support. |
| N20 `align_audio_and_captions.py` | Provider + deterministic | Align voiceover/captions to approved scene timing, trims and output timeline. Check subtitle intervals and measured reading duration. Keep source speech/music actions explicit; if separation is unsupported, require an approved mute/replace plan rather than layering over intelligible source speech. |
| N21 `compile_video.py` | Deterministic media service | Compile the approved edit list with pinned FFmpeg and controlled paths/arguments, private per-job work directories and resource limits. Apply captions, overlays, feasible reviewed masks/crops, cuts/reordering and brand end card. Return an MP4 asset and render metadata, never `ready` by itself. |

### D. Verify and deliver

| ID / suggested node file | Kind | Work and output |
|---|---|---|
| N22 `validate_render_technically.py` | Deterministic | Fully decode output; check streams, duration/aspect, A/V endpoint drift, subtitle bounds, text overflow/safe zones, missing assets, black/frozen frames and required scene/transition samples. Target drift tolerance is configurable; the technical spec's 100 ms is proposed, not a universal product rule. |
| N23 `review_render_semantically.py` | Model + human-readable evidence | Inspect sampled frames and final audio/transcript against the approved plan, language, claims, brand constraints, cultural cautions and source-language leakage. Return located issues with confidence and frame/time references. Automated review is advisory for subjective judgments. |
| N24 `resolve_render_issues.py` | Deterministic/model, bounded | Fix deterministic defects directly when safe; otherwise create a revised edit/voiceover plan and rerender within a configured one-pass limit. Preserve prior render and QA. A critical unresolved issue prevents delivery as successful. |
| N25 `await_final_review.py` | Human gate | Present playable MP4, adapted copy, rationale, evidence, technical/semantic QA and unresolved warnings. Require approval for the exact output snapshot; no model can cross this gate. |
| N26 `package_and_export.py` | Deterministic | Build reproducible report/manifest from pinned artifact versions and link the private MP4. Include source/adapted brief, profile version, evidence, unknowns, scene plan, rubric/revision history, QA and generation timestamp. Archive packaging is P1. |

All stages need explicit `pending/running/succeeded/failed/skipped` results, bounded provider calls and actionable errors. Persist successful artifacts before moving on so Taskiq retry/resume can reuse them. Tool/model output is validated before it can affect persistence, rendering or state transitions.

## Persistence and pipeline observability (required for every plan)

No node may return an AI-generated result that exists only in graph memory or logs. Before a downstream node consumes it, persist the validated input/output, version, status and provenance in PostgreSQL. Reuse the repository's artifact/stage models if available; otherwise Razvan's foundation task must define the shared records and migrations before contributor implementation starts.

Persist at minimum:

- Run/campaign/country/organization IDs; immutable input/profile/product/context snapshot IDs or hashes; implementation, prompt, schema, provider and model versions; creation time and idempotency key.
- For every node attempt: node name, status, attempt, start/finish times, input artifact IDs/hashes, output artifact IDs/hashes, provider/tool calls, bounded token/cost/latency metadata, warnings, error code and retryability. Do not store credentials or private source text in logs.
- Every validated AI output, including intermediate plans, explanations, evaluator scores, revision suggestions and risk flags, as immutable versioned artifacts with parent artifact IDs, source/evidence/passage IDs, confidence and supplied/inferred/verified labels where relevant. Keep raw provider responses only where retention/privacy rules permit; otherwise store a redacted response or structured validated output plus safe metadata.
- Media outputs as organization-owned asset records and immutable references/checksums; keep bytes in private asset storage, never in graph state or PostgreSQL JSON blobs.
- Human decisions separately from model output: reviewer, timestamp, exact artifact hash, decision, comments and superseded version. AI must never write an approval record.
- Experiment name/version/configuration, baseline and variant artifact IDs, fixture IDs, technical metrics, blind reviewer feedback and promotion decision for optional experiments.

Use relational stage/artifact rows as the audit source of truth; graph state should contain IDs and small typed values needed for execution, not be the only history. Write each successful node result transactionally before advancing. Retries reuse a successful artifact for the same input hash/configuration; changed inputs create a new version. Preserve failed attempts and partial outputs so we can identify weak stages and decide what to improve. Scope every query/write by organization and verify referenced assets/evidence belong to that organization.

Do not persist chain-of-thought or hidden reasoning. Persist concise rationales intended for the user, structured decisions, evidence references, evaluator findings and safe execution metadata.

### Contributor implementation plans

These are implementation assignments against the node inventory above. Each contributor implements their assigned node files, service calls, typed contracts, persistence writes and component-level verification in their own branch. Contributor branches must **not import, compose, or otherwise tie their nodes into the shared `graph.py`**. After branches merge, Razvan integrates the nodes and edges in one graph change, checks the combined state schema and confirms dependencies. This avoids graph conflicts and prevents a partial graph from invoking nodes whose contracts have not merged.

All three contributor plans use the persistence rules above. Agree artifact schemas and node input/output contracts first; store these contracts in the shared workflow package before parallel implementation. Keep optional experiment nodes isolated behind disabled-by-default configuration until baseline comparisons are complete. No custom model training or fine-tuning is in scope.

#### Alex — media analysis, creative generation and video quality

**Assigned nodes:** N02, N03, N04, N14, N15, N17, N18, N19, N20, N21, N23, N24; experiment implementations O01–O09, O11 and O13 when selected.

**Implementation plan:**

1. Define provider/media service interfaces and typed artifacts for source metadata, timestamped transcript/OCR, source strategy, localized copy, scene plan, rubric results, revisions, voiceover and render results. Coordinate their shared state/artifact contracts before coding.
2. Implement N02–N04 using the current asset, transcription, AI and video-probe services. Keep source media immutable; record provider/version/confidence and timestamps; make corrected text a new artifact.
3. Implement N14–N18 against the approved strategy artifact. Validate facts and required fields with deterministic service checks; preserve original and revised outputs; cap revision at one.
4. Implement N19–N21 using licensed generic TTS, explicit audio actions, caption/voice alignment and the controlled renderer. Record generated audio/video as private asset rows and store only asset IDs/checksums in artifacts.
5. Implement N23/N24 with timestamped/frame-linked findings and bounded correction/rerender. Keep subjective review advisory and preserve prior renders/QA.
6. Add selected O-nodes as separate modules/services and persist variant outputs, exact config, objective measurements and review results. Keep baseline available and experiments disabled by default.
7. Verify provider schemas/failures, deterministic media limits and owned sample clips; document which checks are fixture-only versus real-provider/render checks. Do not join the central graph in this branch.

**Handoffs:** Razvan provides snapshot, evidence, approval, persistence and worker contracts. Sebi provides user-corrected transcripts/scene notes and approval UX contracts. Alex returns typed node contracts and artifacts to both; graph edges wait for the post-merge integration.

#### Sebi — campaign inputs, review UI, approvals and delivery

**Assigned nodes:** N01, N13, N25, N26; UI/service support for exposing node-stage history, artifacts, media preview, review decisions and experiment comparisons. Own placement selection UX needed by N11. Coordinate optional O08/O10 presentation with Razvan.

**Implementation plan:**

1. Define intake and review contracts with Razvan: selected country/platform/placement, source asset, objective, product and required user attestations. Show unknowns rather than filling them in.
2. Implement N01 validation/snapshot invocation through existing campaign services; display blocking inputs and frozen profile/product/input versions. Do not create a second source of truth in the UI.
3. Implement durable N13 and N25 review interactions. Display exact artifact versions/hashes, rationale, evidence, uncertainty, warnings and playable assets. Persist human decisions through authorized services; graph/model credentials cannot call approval mutations.
4. Implement N26 export/manifest presentation from stored snapshot data and authorized asset URLs. Make repeated exports use the stored generation timestamp and same artifact versions.
5. Add stage history/error/retry presentation so a user and developer can see which node failed, its safe error, persisted outputs, provider metadata and whether recovery reused an artifact. Do not show secrets or internal chain-of-thought.
6. Provide editable transcript/scene correction UI and connect changes as new artifact versions when Alex's node contracts are available. Show experiment baseline/variant comparisons and reviewer feedback only for enabled experiments.
7. Verify organization isolation, approvals bound to exact hashes, mobile/desktop playback, partial/failed states and downloadable manifest. Do not tie nodes into the shared graph in this branch.

**Handoffs:** Alex provides artifact and media contracts; Razvan provides persistence, authorization, pause/resume and run-stage contracts. UI calls these services and does not directly patch graph state or tables.

#### Razvan — evidence, persistence, workflow integration and parallel workers

**Assigned nodes:** N05–N12, N16, N22 and shared persistence contracts/schema/migrations; integrate all contributor nodes into `graph.py` only after branches merge. Implement a separate task for multi-worker parallel execution across child campaigns/countries and plan intra-country parallel branches only where outputs are independent.

**Implementation plan:**

1. Define immutable run snapshot, node-stage attempt, artifact version, evidence link and experiment result records with organization ownership, input hash, schema version, lineage and safe metadata. Add migrations only after checking existing equivalents. Keep media bytes in private storage.
2. Implement N05 organization knowledge retrieval with tenant-scoped citations and freshness; N06 bounded research plan; N07 permitted search/fetch and provenance; N08 audience/interest mappings; N09 competitor/convention evidence; N10 psychology/offer assessment; N11 versioned placement rules; N12 strategy synthesis with conflicts/unknowns; N16 deterministic render preflight; N22 technical media QA.
3. For each node, persist validated result/failure/status before handing state to the next node. Record source URLs only from actual retrieved source rows, raw/provider metadata according to retention rules, and every artifact/evidence/passage reference.
4. **Multi-worker child-country execution:** change the campaign start path to enqueue one independent Taskiq job per target country after records are committed. Remove any country-loop serialization from orchestration; configure worker concurrency and a separate render concurrency limit so one slow render does not block retrieval/copy work. Use per-campaign/country idempotency keys and leases, atomic stage claims, bounded retries, cancellation/deletion checks and output uniqueness to prevent duplicate assets. Keep country-specific failures isolated and report partial completion across markets.
5. **Parallel work within one country:** after shared snapshot, source analysis, organization retrieval and research plan are complete, run independent research branches for audience/interests, competitors/conventions, consumer/offer fit and placement rules concurrently. Fan them into strategy synthesis only after each branch returns success or explicit unavailable/unknown. After approved strategy, copy drafting and edit-plan drafting may run concurrently if both consume the same approved strategy and neither depends on the other's output; join before preflight/evaluation. Render preparation steps that share mutable timeline/audio state remain ordered. Never parallelize approval gates or dependencies.
6. Add configurable limits for per-country workers, provider concurrency, one active render per worker, total organization/run budget and fan-out size. Persist scheduling/attempt/latency data to find bottlenecks. Verify the database pool and storage throughput under the configured concurrency before raising limits.
7. After Alex/Sebi branches merge, compose node factories in `graph.py`, add only dependency-supported edges, and keep graph assembly in this integration change. Resolve import/state conflicts there. Verify the complete graph's state schema, per-node persistence, durable pause/resume and partial failure handling.
8. Run cross-organization, duplicate-delivery, partial-country-failure, concurrency-limit, cancellation/deletion-race and pipeline-resume checks. Record live-provider/render limitations.

**Handoffs:** Alex supplies typed provider/media node interfaces and bounded call behavior. Sebi supplies approval and review service contracts. Razvan publishes shared schemas early, keeps country worker ownership, and owns final graph composition after branch merge.

### Parallel execution plan and dependency rules

**Across child countries:** target-country generation jobs have independent inputs after the source campaign and organization snapshot are frozen. Enqueue all selected countries after commit and let bounded workers run them concurrently. Shared source analysis/retrieval may be cached by immutable source/context hash, but each country's research, language, strategy, creative, approval and output artifacts remain country-scoped. A failure in one country must not cancel siblings; campaign summary reports ready/running/failed/blocked per country.

**Within one country:**

| Parallel group | Required barrier before start | Join condition |
|---|---|---|
| Audience/interest map (N08), competitor/convention research (N09), consumer/offer assessment (N10), placement rules (N11) | Shared immutable source analysis, organization context, target and bounded research plan are persisted | All branches produce versioned output or explicit `unavailable`/`unknown`; then N12 may synthesize |
| Localized copy (N14) and edit plan (N15) | Exact approved strategy, media analysis and source assets are persisted | Both artifacts validate against the same strategy/version before N16/N17 |
| Independent experiment variants | Same baseline and frozen inputs; variant limits/cost budget reserved | Every variant and baseline complete or has an explicit failure; compare only matching fixtures |

Keep these ordered: source probing → transcript/OCR/scene analysis → source strategy; strategy synthesis → approval → creative nodes; voiceover creation → audio/caption alignment → render; render → technical QA → semantic review → final approval → export. No branch may read another branch's uncommitted output. Use LangGraph fan-out/join for the within-country work and Taskiq jobs for cross-country work; do not spawn unbounded tasks from a graph node.

## Merge and integration rule

Alex and Sebi implement their assigned nodes and service contracts in their own branches without modifying `backend/app/infrastructure/workflows/campaign_generation/graph.py` or connecting their nodes to it. Razvan follows the same rule while implementing node files. Once all branches are merged, Razvan owns the single graph-composition change: imports, node registration, ordered/parallel edges, conditional gates, state reducers, retry/timeout policy and compile/runtime validation. If a node contract changes before merge, update the shared contract first and notify affected contributors; do not resolve divergent graph compositions independently in feature branches.

## Graph shape

```mermaid
flowchart TD
  A[N01 Snapshot] --> B[N02 Inspect media]
  B --> C[N03 Transcript, OCR, scenes]
  C --> D[N04 Source strategy]
  D --> E[N05 Organization knowledge]
  E --> F[N06 Research plan]
  F --> G[N07 Market evidence]
  G --> H[N08 Audience and interests]
  G --> I[N09 Competitors and conventions]
  G --> J[N10 Consumer and offer]
  G --> K[N11 Placement rules]
  H --> L[N12 Strategy synthesis]
  I --> L
  J --> L
  K --> L
  L --> M{N13 Strategy approval}
  M --> N[N14 Localized copy]
  N --> O[N15 Edit plan]
  O --> P[N16 Render preflight]
  P --> Q[N17 Evaluate]
  Q --> R{N18 One revision?}
  R -->|yes, once| P
  R -->|no critical blockers| S[N19 Voiceover]
  S --> T[N20 Audio and caption alignment]
  T --> U[N21 Render]
  U --> V[N22 Technical QA]
  V --> W[N23 Semantic review]
  W --> X{N24 Bounded fix?}
  X -->|safe fix / one rerender| P
  X -->|pass| Y{N25 Final approval}
  Y --> Z[N26 Export]
```

Every node also has an error/unknown path to a persisted stage result; the diagram omits those edges for readability. Human gates are durable pauses/resumptions, not sleeping worker processes. Cancellation, organization deletion or superseded snapshots prevent late workers from publishing assets.

## Optional quality experiments

Treat these as opt-in branches behind stable interfaces. Compare against a baseline on the same permitted source assets and target language. Keep the approved baseline render so an experiment failure cannot block delivery.

| Experiment node / option | Why it may improve the final video | How to test and decision rule | Limits / dependencies |
|---|---|---|---|
| O01 `detect_speech_music_and_separation.py` — source separation | Cleaner translated narration and less intelligible original-language bleed when speech and music are mixed. | Compare original audio, provider separation and approved mute/replace plan on owned samples; native reviewers rate intelligibility, artifacts and sync. Enable only if quality is better and rights permit. | Adds compute/provider latency; separation artifacts may be worse than muting. Never silently mix over intelligible source speech. |
| O02 `compare_alignment_methods.py` — timestamped ASR vs forced alignment | Better shot/caption/voiceover timing and fewer subtitle cuts. | Compare word/segment timing error against manually reviewed clips across language/accent/noisy speech; track caption readability and synchronization errors. | Add only supported language models/dependencies; never rewrite corrected transcript as a side effect. |
| O03 `select_voice_and_pronunciations.py` — voice selection and lexicon | More natural local pronunciation, brand-consistent tone and consistent product/brand names. | Generate a small set of licensed voices/reading styles; blind native-speaker ratings for naturalness, trust, pronunciation and fit; preserve a pronunciation dictionary per organization. | No voice cloning. TTS provider terms, language support, cost and voice rights must be checked. |
| O04 `master_audio.py` — denoise, EQ, loudness, ducking | More intelligible narration and consistent perceived volume while retaining useful source ambience/music. | A/B raw TTS versus measured mastering presets; measure loudness/true peak and blind-rate clarity, harshness and music balance. | Keep mastering deterministic and reversible; avoid clipping, pumping or stripping culturally important sound. |
| O05 `extract_adaptive_keyframes.py` — scene-aware frame sampling | Better visual understanding than fixed-rate frames; fewer missed product, gesture or overlay moments. | Compare fixed sampling to scene-change + motion/semantic sampling against human shot notes; measure important-scene recall and redundant frames. | Bound frame count/resolution and privacy/cost; persist timestamp/provenance for every frame. |
| O06 `localize_baked_text.py` — overlay replacement methods | Better localization when source text is baked into footage. | On eligible owned footage, compare crop, solid/brand panel, blur and inpainting/masking; blind-rate legibility, visual damage and text leakage. Keep manual-review fallback. | Inpainting can alter product/people or invent detail. Rights, consent, temporal stability and source-text legibility are gates. Generative editing is not the default. |
| O07 `rank_scene_sequences.py` — hook and pacing alternatives | A stronger opening and smoother story flow may improve human-perceived clarity and attention. | Draft 2–3 strategy-distinct opening/order variants, assess with N17 and blinded target-market reviewers; record preference and rationale. Use actual A/B ad performance only when later supplied with definitions/attribution. | P1 concept. Do not claim predicted CTR, lift or conversion based on rubric or reviewer preference. |
| O08 `generate_local_end_card.py` — template variations | Clearer local CTA, currency/unit treatment and brand recall at the end. | Render approved template variants with same offer; check text size/safe zones and blind-rate CTA comprehension. | Use only approved brand assets and facts; no invented discounts/availability. |
| O09 `review_keyframes_with_vision.py` — independent multimodal critique | Catches scene/copy mismatch, awkward crops, missing product shots and visual continuity issues before approval. | Compare reviewer findings to human QA; track useful issue precision/recall and false alarms; retain evidence frame/time locations. | Advisory node only. It cannot certify cultural appropriateness, legal compliance or platform approval. |
| O10 `adapt_placement_layout.py` — placement-specific safe-zone layout | Improves readability and composition for Reels/Stories/TikTok placements and aspect ratios. | Render placement presets from current verified rule versions; measure overflow/safe-zone violations and review on actual device-sized previews. | P0 supports one selected placement; multiple ratios/placements are P2 (T44). Never rely on stale hardcoded UI chrome dimensions. |
| O11 `add_user_asset_or_licensed_broll.py` — replacement footage | Replaces irrelevant scenes while preserving the approved narrative. | Compare an approved user/stock shot to the source scene with rights provenance, product fidelity, continuity and human review. | P2 (T43). Generative video can be explored only as a provider experiment; no custom training, no unlicensed likeness/product fabrication, and all outputs require disclosure/review. |
| O12 `native_market_review.py` — blinded human comparison | Best check for cultural nuance and natural delivery that automated metrics cannot establish. | Compare original, literal translation and reconstructed cut without revealing method; collect preference and reasons from target-market reviewers. | P1 (T41). Small samples are qualitative, not statistical proof. |
| O13 `compare_tts_providers.py` — provider/model selection | Different supported languages and voices vary materially in prosody, latency and pronunciation. | Use a fixed script/audio fixture; blind-rate naturalness, intelligibility, pronunciation, timing and artifacts; include per-minute cost and latency. Pin the selected configuration per run. | No training/fine-tuning. Provider availability, terms, voice rights and data retention need checking. |
| O14 `search_current_platform_rules.py` — rule refresh | Avoids stale dimensions, durations, disclosure and policy checks affecting render readiness. | Compare saved rule versions to current official documentation before a run; retain source, checked date and parsed rule version; surface changes for review. | Network access can fail; then mark unverified and block claims of placement-ready. Never auto-approve legal/policy interpretations. |

### Experiment scorecard

For every optional branch, store experiment name/version, fixture/source IDs, configuration, provider/tool version, cost/latency, objective technical measures, blind human ratings, issue counts and decision. Run one-factor comparisons first, then test promising combinations to avoid attributing gains to the wrong change. Do not use engagement/performance forecasts as quality measurements. Do not silently promote experimental outputs; retain the baseline and require the same final QA/review gates.

## Suggested implementation order

1. **Foundation:** typed state and artifact references, service interfaces, bounded node retries/timeouts, Taskiq resume/idempotency and durable approval pauses. Keep each node testable with deterministic fixtures; no model state is hidden in global variables.
2. **P0 source-to-plan:** N01–N18. Deliver a source-aware, evidence-backed, approved edit plan and one bounded revision before expanding render complexity.
3. **P0 real video:** N19–N26, including one actual playable MP4, full technical decode, audio/caption sync, QA issues and final user review. Text-only runs branch around N02/N19–N25 as appropriate while still producing analysis/copy/report.
4. **Quality experiments:** prioritize O02/O03/O04/O05/O06/O09/O12 on owned sample clips; add O01 only for mixed speech/music cases, and O07/O10 when placement conventions and review fixtures are ready.
5. **Stretch:** O11 and multiple placement outputs only after rights, artifact lineage, render capacity and final QA are dependable.

## Acceptance and quality bar

- A video run yields a playable MP4; storyboard-only output cannot be marked complete.
- The run preserves source/organization snapshots and artifact lineage; a retry reuses validated outputs and does not create duplicate renders.
- Every material creative change has a strategy rationale and evidence IDs where research informed it.
- Claims, offer, CTA, disclaimers, voice/audio rights and selected placement constraints are checked. Unknown or unsupported items remain visible.
- An approved non-translation change appears in the video plan and rendered output.
- Captions, overlays, localized speech, timing, safe zones and text fit pass deterministic checks; complete decode and representative-frame review succeed.
- Technical defects block readiness. Subjective/cultural risk is reported with uncertainty and human review; no automated score claims platform approval or ad performance.
- User approval binds to the exact strategy/output hash. A model cannot approve or publish.
- Each optional experiment demonstrates repeatable benefit against a saved baseline before becoming a default.

## Source references

- [Product spec: M1, M2, M3, M4, M5, M8, M9, M10 and video requirements](../../spec/product-spec.md)
- [Technical spec: campaign lifecycle and stages](../../spec/technical-spec.md#31-two-pipelines)
- [Technical spec: research and paid-ad services](../../spec/technical-spec.md#7-research-strategic-reconstruction-and-paid-ad-services)
- [Technical spec: creative, video, evaluation and export contracts](../../spec/technical-spec.md#8-creative-video-and-evaluation-contracts)
- [Technical spec: T30–T35, T38, T43–T44](../../spec/technical-spec.md)
- Current first graph: `backend/app/infrastructure/workflows/campaign_generation/graph.py`
