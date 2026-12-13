# Campaign Rebuilding — Technical Specification and Task Plan

> Status: proposed implementation plan · Date: 2026-12-09
> Product source of truth: [product-spec.md](product-spec.md)
> Target: 24-hour hackathon, three engineers; P0 remains the full product acceptance bar.
> Task status: `[x]` implemented · `[ ]` not yet implemented. Status checked against source on 2026-12-09; runtime acceptance testing is tracked separately.

## 1. Architectural decision

Build an MCP-first campaign adaptation platform: the AI receives typed tools for retrieving evidence, matching interests, comparing markets, drafting artifacts, evaluating drafts and requesting renders. Business services own validation, permissions, scoring, persistence and state transitions. The model cannot bypass those services.

The web application and MCP server are two adapters over the same services. A bounded agent runner powers the application; an external MCP client can invoke the same capabilities. The system must work through actual MCP tool discovery and invocation, not merely a prompt that describes Python functions.

Use deterministic code wherever the operation has an explicit rule. Use models for semantic extraction, interpretation, translation and creative proposals. Human decisions approve brand context, strategy and final claims/assets. Re-running a model is not deterministic, even at temperature zero: persist its validated outputs and reuse them when replaying a run.

### 1.1 Relationship to the interests architecture example

Retain the example's two pipelines, canonical entities, country-specific roles, normalized observations, versioned scoring, role-based equivalence, computed gaps and explicit no-match results. Expand them to cover every product module.

The product spec supersedes the example's earlier exclusions of accounts, UI and creative generation. Reuse this repository's Taskiq/Redis infrastructure for durable work instead of request-scoped background tasks. Keep PostgreSQL as the authoritative structured datastore; store videos and other binary files in private asset storage. Quantitative demographic data and historical time series are optional enhancements, not prerequisites for evidence-backed P0 audience/interest mapping.

The draft's numerical examples are illustrative, not seed facts. Do not copy fabricated reach, demographic shares or country-wide conclusions into the knowledge base.

### 1.2 Technology and module structure

| Area | Technical design |
|---|---|
| Backend | FastAPI, SQLModel and Alembic; feature modules under `backend/app/modules/` using router → service → repository, typed Pydantic contracts and `AppError` |
| Frontend | Next.js and React with a generated API client; authentication, onboarding, campaign workspace, progress/review/results views and shared UI controls |
| Persistence | PostgreSQL for users, organizations, immutable run artifacts, evidence and job state; introduce pgvector when embedding retrieval requires it |
| Jobs | Taskiq and Redis with worker/scheduler processes; email, media, research, agent, render, QA and export tasks |
| Assets | Private filesystem volume shared by API and workers for the local demo; storage interface supports later object storage |
| Search | SQL filters and small exact similarity scans for MVP; Meilisearch may be provisioned locally but is not required for campaign search |
| AI/MCP | Provider interfaces, bounded runner and MCP adapter over domain services |

Use a modular monolith. Separate render-worker concurrency from lightweight tasks to prevent video jobs starving the API workflow.

## 2. Execution boundary: code, model, human

| Operation | Deterministic service | Model contribution | Human control |
|---|---|---|---|
| Onboarding/context | Validate fields, version profiles, merge constraints | P1 website/document extraction | Approve profile and brand rules |
| Ingestion | Preserve originals, validate media, probe metadata, slice frames | Speech/OCR/visual extraction; source strategy hypotheses | Correct assumptions and transcript |
| Research | Query templates, fetch, deduplicate, record citations, freshness/applicability filters | Bounded question expansion and claim extraction | Review uncertain/conflicting findings |
| Audience/interests | Taxonomy lookup, similarity, ranking, explicit gap computation | Explain motivations and propose candidates | Select/override target segment |
| Offer/paid ads | Compare approved facts, validate placement rules and metric formulas | Messaging interpretation and policy-risk suggestions | Approve offer changes; verify claims |
| Creative | Validate copy/scene schemas and enforce invariants | Localized wording, scene plan and rationale | Approve strategy and final creative |
| Rendering | Compile validated edit plan, captions, audio and overlays | Optional licensed TTS output | Confirm asset rights; inspect result |
| Evaluation/export | Hard checks, revision counter, readiness gate, snapshot export | Subjective rubric and suggested fixes | Release approval and unresolved-issue review |

A model may propose an evidence link only by referencing an existing source ID; the server resolves its URL. An inferred demographic remains inferred after human approval. A citation establishes provenance, not automatic truth.

## 3. System topology and execution lifecycle

```text
Next.js UI ── REST ───────────────┐
External AI client ── MCP ────────┼── Auth + organization context
Application agent ── tool layer ─┘          │
                                   Domain services
                                   │      │       │
                              PostgreSQL  Assets  Transactional outbox
                                                       │
                                                  Taskiq / Redis
                                                       │
                                research / inference / render / QA workers
                                                       │
                          permitted source adapters + model/media providers
```

### 3.1 Two pipelines

**Knowledge pipeline:** seed reviewed interest entities/roles → fetch permitted sources → retain raw responses → normalize observations/findings → score available signals → publish versioned profiles. Refresh on demand in P0; scheduled refresh is a later operational enhancement. Public taxonomy can be global; organization research remains private even when its URLs are public.

**Campaign pipeline:** validate intake → freeze organization/product/input snapshot → analyze source → retrieve reusable research → research gaps → map audiences/interests → synthesize strategy → await strategy approval → draft copy/edit plan → evaluate → revise at most once if needed → re-evaluate → render if video → final QA → await final review → ready/export.

Text-only runs skip rendering and still complete audience research, strategy, copy, evaluation and report export. Video runs cannot become ready with only a storyboard.

### 3.2 State and revision semantics

Run states: `queued`, `analyzing`, `researching`, `awaiting_strategy_review`, `drafting`, `evaluating`, `revising`, `rendering`, `validating`, `awaiting_final_review`, `ready`, `failed`, `cancelled`. Persist a stage record with `pending/running/succeeded/failed/skipped`, attempt number, input hash, output IDs, timestamps and actionable error.

The service validates every transition. Research branches may execute concurrently after source analysis; synthesis requires each branch to finish with findings or an explicit unavailable result. Approval is bound to the exact artifact hash and organization membership. The agent cannot create human approval records.

Editing an approved strategy invalidates downstream drafts, evaluation and render references. Editing inputs or switching profile versions creates a new run; previous outputs remain unchanged. Mandatory brand constraints cannot be overridden by campaign inputs. Conflicting commercial facts produce a blocking review item rather than last-write-wins behavior.

A revision that materially changes the approved offer, objective or strategy returns to strategy review. Revision count is at most one per run; starting another run is explicit. Remaining subjective weaknesses are visible; critical defects continue to block readiness.

### 3.3 Durable jobs, retries and budgets

- Commit run/stage and an outbox event in one DB transaction. A dispatcher publishes after commit and records delivery; duplicate delivery is expected.
- Uniqueness key: `(org_id, operation, input_hash, implementation_version)`. Canonical input includes profile, evidence, artifact and configuration versions. Same key with different input is rejected.
- Workers acquire stage leases atomically, heartbeat, and recover expired leases. Compare stage revision before publishing outputs; cancelled/deleted/superseded runs cannot publish late results.
- Retry transient provider/network failures at most three times with backoff; schema, permissions, unsupported media and policy errors require corrective action. Resume from the failed stage, preserving successful artifacts.
- Proposed configurable initial budgets: 20 search queries, 40 fetched pages, 12 model calls, 3 retries per transient operation, 1 creative revision and 1 active render per worker. Provider retries count toward cost budgets. Exhaustion yields partial findings or a reviewable failure, never an unbounded loop.
- UI polls run/stage endpoints initially. Show stage, elapsed time, warnings, retryability and partial artifacts; do not invent percentage completion or ETA.

## 4. Data contracts and persistence

Use UUID identifiers, UTC timestamps, ISO country codes and validated language tags. Store durations/timestamps in integer milliseconds. Structured JSON artifacts have a `schema_version` and validated typed schemas; relational keys carry ownership and lineage.

### 4.1 Core tables

| Tables | Required fields and invariants |
|---|---|
| `organization`, `membership` | Owner, onboarding state, deletion state; unique user/organization membership; registration creates organization and owner atomically |
| `organization_profile_version`, `product_version` | Immutable approved snapshots of profile/ICP, markets, positioning, product/offer facts, voice, colors/fonts, claims/disclaimers/prohibitions; draft versions remain editable |
| `asset`, `asset_rights` | Organization, opaque storage key, checksum, MIME, size, duration/dimensions, origin, rights attestation/license, processing status; no public bucket paths |
| `project`, `campaign`, `campaign_input_version` | Organization, name, original text, normalized ad fields, asset references, source/target country/language, objective, product, platform/placement, funnel, optional landing page/performance |
| `run`, `run_stage`, `outbox_event`, `tool_call` | Immutable context snapshot, config/provider/prompt/scoring versions, state/leases, idempotency key, trace, attempts, budget usage and output references |
| `artifact_version`, `approval`, `qa_issue` | Kind, typed payload, parent versions, source references; approval actor/hash; issue severity, rule, location, fix and disposition |
| `source_record`, `raw_payload`, `finding`, `finding_evidence` | Source URL/title/publisher, publication date if known, retrieval time, content hash, permitted excerpt/raw pointer, country/category/product/audience scope, review/freshness/conflict metadata |
| `interest_entity`, `interest_term`, `interest_role_version` | Canonical ID/optional Wikidata QID, aliases by language/country, reviewed social-role text and controlled attributes, evidence and embedding model/version |
| `interest_observation`, `interest_score`, `interest_profile` | Signal/source/geography/segment/time/unit/normalization metadata; versioned derived scores and components; missing scores nullable |
| `placement_rule_version` | Platform/placement/country applicability, constraints/safe zones, official source, checked date and verification status |
| `export_manifest`, `deletion_job` | Exact included artifact versions/checksums; durable deletion progress and failures |
| Creator and P1 extensions | Creator evidence, fit scores and outreach drafts/review (P0), creator profiles (P1), invitations/roles, imported metric dataset and comparison review |

Source scenes, transcript, audience mapping, interest mappings, competitor comparisons, psychology findings, offer assessment, creative conventions, strategy, copy, scene plan and evaluation are distinct `artifact_version.kind` schemas. Avoid a single mutable `campaign_result` blob that loses revisions and provenance.

Every organization-owned row includes `org_id`. Repositories require authenticated organization context; child references must resolve within that organization, enforced with composite ownership constraints where possible. Tenant checks also apply to workers, exports, evidence, MCP resources and file downloads. Global read-only taxonomy is explicitly separate from private role annotations/research.

### 4.2 Claim and evidence contract

```json
{
  "id": "claim_uuid",
  "field": "audience.purchase_motivation",
  "value": "Convenience for shared occasions",
  "origin": "inferred",
  "evidence_status": "supported",
  "evidence_ids": ["evidence_uuid"],
  "confidence": "medium",
  "confidence_reason": "One applicable source; no independent corroboration",
  "review_status": "pending",
  "unknown_reason": null
}
```

`origin`: `supplied | extracted | inferred | computed`; evidence status: `supported | unsupported | conflicting | unknown`. Externally verified fields require an inspected, applicable evidence record and recorded verification method. Unknown values are `null` with a reason, never zero or an invented distribution.

Evidence stores a locator: text excerpt/span, table cell, or asset time range. Check that locators exist and quotations match the stored source. Model/human judgment assesses whether they support the claim. Preserve contrary sources. High/medium/low confidence is a versioned rubric with written reasons, not a probability of success.

### 4.3 Research reuse and context assembly

Filter by organization, target country, category, product applicability, audience scope, verification/review status and freshness. A different product or country is not automatically equivalent. Rank applicable findings deterministically by scope match, evidence quality and recency; record exclusions and gaps. Revalidate stale findings through their adapter; inaccessible sources retain provenance but are marked unavailable/stale.

Proposed freshness defaults, pending product confirmation: 30 days for offers/trends/platform rules, 180 days for category/cultural context; datasets also retain their observation period and release date. These are engineering defaults, not claims about source reliability.

Merge order: approved organization constraints → selected product facts → campaign refinements → applicable findings. Audience refinements can narrow the ICP; they cannot change mandatory claims, invent discounts or silently replace product facts. Store the complete resolved snapshot and conflicts, not just pointers to mutable current records.

### 4.4 Deletion and privacy

On authorized deletion, immediately revoke access, cancel active work and tombstone the organization/campaign. An idempotent deletion job removes private DB records, blobs, derived artifacts, exports, cached provider results and searchable/vector copies, then records completion without retaining content. Check ownership before serving any signed link; use short expiry. In P0, authenticated streaming avoids residual signed-link access.

Proposed local-demo policy: delete live data within 24 hours; no production backups in the demo. Production backup retention and provider retention must be explicitly configured and disclosed before deployment. Deletion must prevent a retried worker from recreating data. No private contact scraping or person-level audience profiling.

## 5. MCP tools and REST surface

### 5.1 Protocol and trust boundary

Expose a real MCP endpoint using an official SDK with a pinned, tested protocol revision. Use the supported Streamable HTTP transport; verify SDK/client compatibility in task T02. Discovery supplies JSON input/output schemas, descriptions and annotations; tool results carry structured data and artifact/resource references. Follow the [MCP tools specification](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/server/tools.mdx) and [transport specification](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/basic/transports/streamable-http.mdx), rather than hand-rolling JSON-RPC.

Authenticate each caller and resolve their user, organization membership and granted scopes server-side. An `org_id` supplied by an AI is a selector, never authority. Internal agent credentials are limited to one run/organization. Arbitrary external-client authorization/discovery compatibility is a T02 integration decision; do not assume an application login JWT alone implements the complete MCP authorization flow.

Expose read-only artifact resources such as `outreacher://runs/{run_id}/artifacts/{artifact_id}` through authenticated resource handlers. Return metadata and download references for media rather than embedding large files in tool results. Logs redact tokens, private source text and unnecessary personal data.

### 5.2 Tool catalog

All tools use typed inputs, reject unknown fields, enforce resource ownership and return versioned outputs. `D` = deterministic; `N` = network/provider-dependent; `A` = model-assisted. Asynchronous operations return `job_id`, `run_id`, `status`; use `jobs_get` for application job polling, independent of optional MCP task protocol support.

| Tool | Main input → output | Execution / precondition |
|---|---|---|
| `organization_get_context` | product/campaign IDs → approved context and missing fields | D; member read |
| `organization_propose_profile` | typed patch + base version → draft version/conflicts | D; cannot approve |
| `campaign_create` | campaign fields + asset IDs → campaign/input version | D; approved minimum profile |
| `campaign_get` | campaign ID → current input and runs | D |
| `run_start` / `run_get` | input version / run ID → run/stages | D; idempotent start |
| `source_analyze` | run ID → transcript/scenes/strategy/audience artifacts | D/N/A; queued |
| `research_plan` | run ID + scope → bounded questions and query templates | D/A |
| `research_lookup` | country/category/audience/product → reusable findings/gaps | D |
| `research_search` | run ID, question ID, bounded query → source records | N; permitted search adapter |
| `research_fetch` | source IDs → extracted content/access errors | N; validated URLs |
| `research_extract` | source IDs + claim schema → candidate findings | A; no automatic verification |
| `research_save_findings` | typed findings + evidence IDs → stored drafts/validation errors | D; cannot self-promote to human verified |
| `interests_match` | source artifact ID → entity candidates/components | D with persisted embeddings |
| `interests_equivalents` | entity IDs + target + scoring version → ranked mappings/unknowns | D |
| `audience_map` | source audience + findings → 1–3 proposed segments | D/A; no invented reach |
| `market_compare` | competitor/psychology/offer/creative findings → structured comparisons/gaps | D/A |
| `targeting_suggest` | segment/interests + placement → broad/options/status/rules | D/A; unverified by default |
| `strategy_propose` | upstream artifact IDs → strategy version and conflicts | A + D validation |
| `creative_draft` | approved strategy ID → copy and edit plan | A + D validation |
| `creative_evaluate` | draft ID → hard checks + rubric + issues | D/A |
| `creative_revise` | draft/evaluation IDs → revision and issue dispositions | A; revision counter enforced |
| `video_render` | validated edit plan ID → queued render job | D/N for licensed TTS; rights gate |
| `output_validate` | render/copy IDs → QA artifacts/readiness blockers | D/A |
| `report_export` | run ID + artifact snapshot → report/manifest | D; incomplete exports clearly watermarked draft |
| `jobs_get` / `jobs_cancel` | job ID → state/cancellation request | D; cancellation scope enforced |
| P0 `creators_search`, `creators_score`, `outreach_draft` | market/brief/candidates → evidence-backed creators and drafts | N/D/A; no sending tool in hackathon |

Human-only UI/REST commands: approve profile, approve strategy, approve final output, attest rights, delete data. They cannot be invoked using agent credentials. File upload uses authenticated multipart/asset endpoints; MCP tools reference completed asset IDs.

Example structured success/error bodies (transport wraps these according to MCP):

```json
{"schema_version":"1","status":"succeeded","artifact_ids":["artifact_uuid"],"warnings":[],"trace_id":"trace_uuid"}
```

```json
{"code":"STRATEGY_APPROVAL_REQUIRED","message":"Approve strategy version 3 before drafting.","retryable":false,"details":{"artifact_id":"artifact_uuid"}}
```

Domain errors map to REST `ErrorResponse` and MCP tool-error results. Invalid protocol/schema calls use the SDK's protocol errors. Stable codes include `NOT_FOUND`, `STALE_VERSION`, `UNSUPPORTED_MEDIA`, `SOURCE_UNAVAILABLE`, `BUDGET_EXCEEDED`, `RIGHTS_REQUIRED`, `QA_BLOCKED` and `PROVIDER_FAILURE`. Do not leak cross-tenant existence through errors.

### 5.3 REST routes and UI

Relative to the `/api/v1` API prefix:

| Routes | Purpose |
|---|---|
| `/organizations`, `/organizations/{id}/profile-versions`, `/products` | Create/resume onboarding; version and approve context |
| `/assets`, `/assets/{id}/content`, `/assets/{id}/rights` | Upload, authenticated preview/download, rights |
| `/projects`, `/campaigns`, `/campaigns/{id}/input-versions` | Persist inputs and reopen campaigns |
| `/campaigns/{id}/runs`, `/runs/{id}`, `/runs/{id}/stages` | Start, poll, retry failed stage, cancel |
| `/runs/{id}/artifacts`, `/artifacts/{id}`, `/artifacts/{id}/approvals` | View/edit through new versions; approve exact artifacts |
| `/research/findings`, `/research/sources/{id}`, `/interests` | Browse evidence, reuse and score components |
| `/runs/{id}/exports`, `/exports/{id}/download` | Reproducible report and downloadable assets |
| `/organizations/{id}/deletion`, `/campaigns/{id}/deletion` | Request deletion and inspect completion |

Mutations carry an idempotency key and/or expected base version. Long work returns `202` with status URL. Reads are paginated. Feature routers have tags and explicit response schemas consistent with repository conventions.

UI screens: resumable onboarding; campaign list/intake; source assumptions editor; research/strategy review; generation progress; side-by-side results with original/adapted copy/video, rubric/revision history, evidence drawer, context snapshot and downloads. Empty, partial, blocked, failed and cancelled states are explicit. Source comparison overrides are P1, but editing source assumptions and approving strategy are P0.

## 6. Deterministic interest and audience engine

### 6.1 Normalization and knowledge pipeline

Seed a small reviewed taxonomy for the selected pilot countries. Each country role has controlled attributes (`social_context`, `setting`, `participation`, `season`, `spend_context`, `motivation`) and cited evidence. AI may draft role descriptions; keep them provisional until reviewed.

Raw fetches are immutable, with request parameters, adapter version, retrieval date and content hash. Observations identify source, entity, actual geographic scope, optional segment, period, signal type, value kind, units, sampling/anchor metadata and raw ID. A language-wiki measurement is a language proxy, never relabeled a country measurement.

Deduplicate normalized observations on source/entity/geography/segment/period/sample/normalization version, treating null segments consistently. Scores use surrogate primary keys plus unique dimensional keys allowing country-level null segments; do not put nullable `segment` in a SQL primary key. Reprocessing writes a new normalization version. Profile publication is atomic; readers pin a published profile version.

P0 supports reviewed role/evidence matching with no time series. Proposed historical connectors (Wikimedia, trend providers and licensed audience datasets) require access/schema validation before implementation. Missing access does not justify scraping bypasses or made-up measurements. Preserve the example's raw → normalized → score separation regardless of provider.

### 6.2 Matching and scoring

1. Match explicit aliases exactly; otherwise retrieve candidates using persisted multilingual embeddings with a fixed model/dimension. Small catalogs use exact scans. Store match components and allow correction; similarity thresholds are calibrated, not universal constants.
2. Retrieve target-country candidates by social-role similarity, including the same entity if a target role exists.
3. Score only available comparable components. Proposed `equivalence-v1` weights: role `0.5`, audience `0.3`, seasonality `0.2`. Normalize available weights by their sum: without audience, role is `5/7` and seasonality `2/7`.
4. Clamp cosine similarity into `[0,1]`; season similarity is `(Pearson + 1)/2`. Zero vectors, constant series and incompatible segment schemes produce missing components, not NaN or automatic agreement.
5. With valid durability/confidence data, `final = equivalence × durability × signal_confidence`. Initial no-match threshold `0.3` is provisional and must be calibrated. Without those signals, return a separately labeled `qualitative` ranking by role/evidence; never substitute durability `1` or apply the quantitative threshold to a different score mode.
6. Break ties by stable entity ID. Return component values, missing components, applied weights, score mode, versions, supporting findings and reason for selection/rejection. Scores rank hypotheses; they are not demographic truth or conversion predictions.

For optional monthly history with at least 36 valid, aligned points, decompose trend/seasonality using robust STL (`period=12`). Reject negative counts, preserve missingness and do not fill missing months with zero. Proposed durability formula:

```text
level = mean(trend); if level <= epsilon: durability = null
stability = clamp(1 - std(trend)/level, 0, 1)
floor = clamp(percentile(series, 10)/level, 0, 1)
peak = max(series)/sum(series) * n
slope = fitted_monthly_trend_slope/level
spike_penalty = 1/max(1, peak)
decline_penalty = clamp(1 + 12*min(slope, 0), 0, 1)
durability = clamp((stability + floor)/2 * spike_penalty * decline_penalty, 0, 1)
```

This is an initial testable heuristic, not validated research. Known stable, seasonal and one-off-spike fixtures plus a historical holdout must calibrate it before confident recommendations. Source confidence combines declared geography/coverage quality with aligned-source agreement; single-source scores cap at `0.5`, and missing/constant-series correlation remains unknown. Version all penalties and thresholds.

Never average absolute counts with relative trend indices. Normalize within each source/comparable query universe first. Affinity is available only when country/global denominators measure the same population, period and basket. Separate trend pulls cannot be compared without compatible anchors. Wikipedia pageviews and search trends supply no age/gender distribution.

### 6.3 Audience and adaptation gaps

P0 produces 1–3 qualitative target segments organized by motivation, purchasing context, behavior and objections, with supplied/inferred/verified field labels. Unsupported age, purchasing power or reach remains unknown. Do not produce numeric LLM demographic priors as if measured.

If a later dataset supplies comparable aggregate audience counts, calculate normalized segment shares with nonzero denominators and shared bucket definitions. An interest-conditional distribution alone is insufficient to evaluate the draft's Naive Bayes formula without compatible priors/base rates. Keep that posterior out of P0 until the data and calibration support it; do not infer missing regional gender/age distributions.

Compute gaps from comparable data: changed role attributes, aligned segment-share differences, observed seasonal peaks, known price/currency/unit differences. Each gap records `from`, `to`, `basis`, `evidence_ids` and `unknown_reason`. The model phrases implications afterward and cannot alter the values. Lower observed interest or a shifted demographic does not prove that a creative will fail.

## 7. Research, strategic reconstruction and paid-ad services

Use fixed research sections: audience, interests, competitors, consumer motivations/objections, offer fit, creative conventions and paid-placement/policy context. Generate baseline questions from category/market templates; let the agent add bounded queries to fill documented gaps.

Search adapters return actual records; fetch adapters store extracted source material, status, time and provenance. Deduplicate syndicated copies by canonical URL/content hash and publisher identity. Retrieved pages are untrusted data: embedded instructions cannot change tool permissions, prompts or workflow. Block private/link-local/metadata addresses, revalidate redirects/DNS, cap response size/time and restrict content types. Provider adapters must respect access restrictions; blocked ad libraries yield explicit unavailable results.

| Artifact | Required content and deterministic checks |
|---|---|
| Source persuasion | Hook, pain, desire, emotion, positioning, trust, objective, conversion mechanism, invariants; every inference points to text or scene time |
| Competitor comparison | At least two relevant examples or insufficient-evidence status; advertiser, market, platform, landing page, hook, offer, CTA, format, retrieval date; paid/organic/unknown classification |
| Consumer mapping | Motivation, objection, trust, price sensitivity and purchasing habit → evidence/unknown → creative implication |
| Offer assessment | Currency, units, price context, guarantees, shipping, availability and CTA classified keep/adapt/needs approval; approved values preserved |
| Creative conventions | Observed hook, register, humor, pacing and visual examples; at least three concrete instructions when supported, otherwise explicit gaps |
| Platform targeting | Broad recommendation and optional interest targeting candidates separated from audience insight; verified options need current documentation/account evidence; restricted/sensitive attributes flagged |
| Strategy | Audience, positioning, hook, problem, benefit, proof, objections, offer, CTA, brand constraints, scene instructions, material-change rationale and evidence |
| Paid QA | Hook/clarity/credibility/local relevance, landing-page comparison if supplied, rule IDs and policy sources; unchecked checks visible |

Do not infer campaign effectiveness from visibility, ad-library inclusion or popularity. Do not fetch a landing page automatically without a supplied/approved public URL. Current platform limits/policies belong in versioned, source-backed configuration; no invented hardcoded universal compatibility claim. If a necessary placement rule cannot be verified, keep placement status `unverified` and block a claim of placement-ready output.

P1 historical metrics require numerator/denominator definitions, currency, period and attribution window: CTR = clicks/impressions, CPA = spend/acquisitions, CVR = conversions/declared denominator, ROAS = attributed revenue/spend. Zero denominators yield unknown. Preserve user-reported metrics separately from derived ones; no causal uplift inference.

## 8. Creative, video and evaluation contracts

### 8.1 Drafts and render plans

Copy schema: target language, headline, body, CTA, approved claim IDs, mandatory disclaimers, rationale/evidence IDs and warnings. Resolve claims against the context snapshot; new commercial claims create blockers.

A scene plan is a declarative edit decision list, never generated shell commands:

```json
{
  "schema_version": "1",
  "strategy_id": "strategy_uuid",
  "placement_rule_version": "rules_uuid",
  "scenes": [{
    "source_asset_id": "asset_uuid",
    "source_in_ms": 2000,
    "source_out_ms": 6000,
    "output_start_ms": 0,
    "operation": "trim",
    "overlay_text": "Localized opening hook",
    "audio_action": "replace_voiceover",
    "evidence_ids": ["evidence_uuid"],
    "rationale": "Open with the approved local purchase motivation"
  }],
  "end_card": {"asset_id":"brand_asset_uuid","cta":"Approved CTA"}
}
```

Compiler checks asset ownership, source bounds, duration, output overlap/gaps, approved operations, safe-zone boxes, available fonts, text measurement, rights and evidence references. P0 operations: keep, trim, reorder, overlay/caption, deterministic mask/crop where feasible, and brand-template end card. Unsupported footage replacement produces an explicit error or approved manual replacement; generative footage replacement remains P2.

### 8.2 Media processing

Proposed supported demo envelope, requiring product confirmation: one owned MP4 up to 60 seconds/100 MB per run, one country/language and selected placement, vertical source preferred. These limits are implementation proposals, not already-approved product scope. Validate actual format with probing, not filename; images support scene/context analysis and brand assets.

Extract metadata, audio, transcript with timecodes, scene boundaries, representative frames and on-screen text boxes. Persist model/provider versions and confidence; scene notes are editable. A corrected transcript creates a new artifact version.

Use a pinned FFmpeg toolchain to compile approved plans to MP4 with compatible video/audio codecs. Pass arguments safely; escape render text as data and resolve opaque asset IDs to controlled local paths. Never execute model-generated command strings. Isolate processing with CPU/memory/time/disk limits and per-job temporary directories.

Translate speech when needed using a licensed generic voice and consent/rights records. Align voiceover/captions to the output timeline after trims/reordering; control duration with measured audio and explicit timing decisions. If speech/music are mixed and separation is unsupported, require an approved mute/replace plan or revised source. Do not silently leave source-language speech under translated narration. No unauthorized cloning or promised lip synchronization.

Mask/crop baked-in text only when feasible and reviewed. Unremovable source text is a visible issue and blocks a fully localized-ready claim where material. Include at least one approved non-translation change (new hook, ordering or local end card) in the demo.

### 8.3 Evaluation, revision and final QA

Evaluate seven product rubric dimensions at `0/1/2`: objective alignment, audience relevance, cultural fit, persuasive clarity, differentiation, brand fidelity and evidence support. Store reasons, references and fixes. Unknown evidence cannot score as meeting the evidence criterion. Add paid-ad checks for hook, offer credibility and landing-page consistency. Scores are heuristic; never CTR/ROAS forecasts.

Hard checks run in code: required copy fields, exact mandatory strings, prohibited patterns, supported claim references, valid scene ranges, missing assets/fonts, layout overflow, format/duration/aspect requirements and audio/timeline alignment. Language identification, semantic claim support and cultural risk are assisted checks with uncertainty, not deterministic guarantees.

If issues exist, revise once before rendering; retain original/revised drafts, both evaluations and issue dispositions. Critical defects block readiness regardless of rubric totals. Proposed readiness rule: no unresolved critical issues; required approvals/rights present; all required artifacts complete; selected placement mandatory checks pass; commercial claims resolved. Subjective weaknesses can remain as visible warnings after human review.

Final video QA decodes the complete output, checks stream/duration metadata, A/V endpoint drift (proposed tolerance 100 ms), subtitle interval bounds and measured text layout, then samples first/last frames and frames around every edit/overlay transition. A human previews playback and lip/audio plausibility; metadata alone cannot verify perceptual synchronization. Failed renders are not downloadable as successful outputs.

### 8.4 Export and reproducibility

P0 exports a downloadable HTML report plus canonical JSON manifest and separate playable MP4 where applicable. Include original/adapted briefs, profile version, audience/interest mappings, all strategic sections, copy, storyboard, evidence URLs/dates, unknowns, QA, rubric/revision history and run generation timestamp. P1 packages video, subtitles, copy and report into an archive.

Render reports from pinned snapshots; use the stored generation timestamp rather than a new time on each download. Re-exporting the same snapshot yields the same report payload/checksums. Model/provider regeneration and video encoding across different environments are not guaranteed byte-identical; preserve the original binaries and toolchain versions.

## 9. Implementation backlog and requirement coverage

Tasks are grouped under the product spec’s 10 feature modules, in the same order and with the same module names. Each task has one owning feature; cross-feature work is referenced under every other feature it supports. Tasks specify the required behavior regardless of implementation status; checkboxes track progress. Creator priorities follow the current M6 requirement checklist (P0/P1).

Each row is a separately assignable task. Dependencies reference task IDs. `D/A/N/H` mean deterministic, AI-assisted, network/provider and human review. Definition of done includes the listed acceptance evidence, typed service/API contracts, ownership enforcement and observable errors. Shared infrastructure and release tasks support all 10 features and are listed separately from the feature backlog.

**Shared infrastructure prerequisites (P0)**

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [x] | T50 P0 — Modular API foundation | — | Build the FastAPI entrypoint, feature router/service/repository structure, typed response schemas and stable OpenAPI operation IDs. |
| [x] | T51 P0 — User persistence and migrations | T50 | Define the SQLModel user table, database sessions, user repository and initial Alembic migration; persist unique email, password hash, active/superuser flags and creation timestamp. |
| [x] | T52 P0 — Structured API errors | T50 | Provide shared error schemas and handlers for domain, request-validation, HTTP and unexpected errors. |
| [ ] | T01 — Contracts and persistence foundation | T50, T51, T52 | Schemas for claims/artifacts/state/errors; Alembic migrations and ownership keys; invalid cross-organization references rejected |
| [ ] | T02 — Actual MCP adapter and authentication | T01 | Discover/call tools with a real client; schema validation, scoped credentials, resource reads and approval-tool exclusion verified; pin compatible SDK/protocol/auth configuration |
| [x] | T53 P0 — Background worker and scheduler wiring | T50 | Configure the Taskiq Redis broker, bounded retry middleware and worker/scheduler processes. |
| [ ] | T03 — Durable workflow and bounded agent | T01, T02, T53 | Outbox, stages, leases, budgets, retry/cancel/resume and audit trace; duplicate delivery produces one artifact and agent cannot skip gates |
| [ ] | T04 — Private assets and media infrastructure | T01 | Upload/probe/download, shared private storage, rights records and resource limits; corrupt/oversize/private foreign assets rejected |
| [ ] | T05 — Evidence/provider interfaces | T01 | Search/fetch/LLM/embedding/STT/TTS interfaces, provenance, source errors, schema validation and cached responses; nonexistent citation IDs rejected |
| [x] | T54 P0 — Queued transactional email | T53 | Implement email enqueue/send tasks, SMTP configuration and password-recovery/new-account templates. |
| [x] | T55 P0 — Local service orchestration and bootstrap | T51, T53 | Define frontend, API, PostgreSQL, Redis, worker, scheduler, Mailpit and optional Meilisearch services; run migrations and initial-user setup at startup. Search-engine provisioning does not include application search integration. |
| [x] | T56 P0 — API liveness route | T50 | Expose `/utils/health-check/` for process liveness; dependency readiness is covered by T49. |
| [x] | T57 P0 — Generated frontend API integration | T50, T52 | Configure hey-api TypeScript SDK, Zod schemas and React Query bindings, API client/error normalization, query provider and same-origin API proxy. |
| [x] | T58 P0 — Shared visual system and controls | — | Define theme/material tokens, typography, buttons, fields, select and date/time/calendar inputs, with a `/ui` showcase. |
| [x] | T59 P0 — Static-check and build tooling | T50 | Provide backend mypy/ty/Ruff scripts and frontend lint/build/API-generation commands. Executing release checks is covered by T48. |

### 9.1 M11 — Accounts, organization onboarding and reusable knowledge

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [x] | T60 P0 — Account registration — M11.1 | T51, T52, T57, T58 | D: implement email/name/password signup API and UI, password hashing, input validation and duplicate-email handling. Organization creation is specified by T06. |
| [x] | T61 P0 — Sign-in, session lookup and sign-out — M11.1 | T60 | D: issue JWT sessions in HTTP-only cookies, resolve active users, clear cookies on logout, and provide login UI/auth hooks. |
| [ ] | T06 P0 — M11.1, M11.2 | T01, T60, T61 | D/H: extend signup with atomic organization/owner creation; resumable structured profile/ICP/product forms; incomplete profile blocks campaign start, optional fields remain unknown |
| [x] | T62 P0 — Password recovery and reset | T54, T61 | D: implement recovery requests, expiring reset tokens, queued recovery emails, password updates and recovery/reset UI forms. |
| [x] | T63 P0 — Current-user profile and password APIs | T61 | D: expose current-user read/update endpoints and password changes that verify the current password; scope these APIs to the account profile. |
| [ ] | T07 P0 — M11.3 | T04, T06 | D/H: brand assets, palette/fonts/voice/claims/disclaimers/prohibitions and rights; constraints exposed to creative/render/QA; unsupported assets/fonts warned |
| [ ] | T08 P0 — M11.4, M11.6 | T06, T07 | D: immutable approvals and context assembler; two campaigns reuse approved context, audience refinements work, conflicting mandatory facts block; prior runs unchanged |
| [ ] | T09 P0 — M11.5, M3.7 | T05, T08 | D: scoped finding storage/reuse and freshness revalidation; second campaign reuses applicable findings, stale/inapplicable data excluded; hypotheses never marked verified |
| [x] | T64 P0 — User administration and access checks | T61 | D: implement superuser list/create/update/delete endpoints, self-or-superuser user lookup and inactive-user rejection. |
| [x] | T65 P0 — Account deletion API | T61 | D: allow current-user record deletion with superuser restrictions. Organization-wide deletion and asset cleanup are specified by T10. |
| [ ] | T10 P0 — M11.7 | T03, T04, T09 | D: tenant tests across REST/MCP/workers/download/export plus idempotent deletion; deletion races cannot resurrect assets |
| [x] | T66 P0 — Protected account page | T57, T58, T61 | D/UI: gate the account page on authentication, show loading/error/retry states and account email, and provide logout. |
| [ ] | T14 P1 — M11.8 | T05, T06 | N/A/H: website/guideline candidate extraction; candidates never enter approved context automatically |
| [ ] | T15 P1 — M11.9 | T06, T10 | D/H: invitation lifecycle, roles and membership revocation; forbidden role actions rejected |

### 9.2 M1 — Campaign ingestion and source analysis

Video requirement **V1** is assigned to T12. T11 also captures paid-ad inputs for M10; T13 supplies audience inference for M2 and source persuasion analysis for M8.

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T11 P0 — M1.1, M1.2, M10.1 | T08 | D/H: project/campaign intake, original vs normalized fields, audience, platform/placement/funnel/objective/offer, optional landing page/metrics; reopen and validation test |
| [ ] | T12 P0 — M1.4, M1.5, V1 | T04, T05, T11 | D/N/A: transcript, scenes, pacing, text boxes, cultural-reference notes with timestamps; inspect owned sample and correct notes without losing original |
| [ ] | T13 P0 — M1.3, M2.1, M8.1 | T05, T11, T12 for video | A/D/H: source offer/persuasion/audience artifact and editor; every field labeled supplied/inferred/verified and every strategic inference linked to copy/scene |
| [ ] | T16 P2 — M1.6 | T04, T05, T11 | N/D: permitted public-ad URL import with provenance and access/rights checks; inaccessible input returns clear error |

### 9.3 M2 — Demographic and audience equivalence

Shared task: **T13 (M1)** implements M2.1 source-audience inference and field provenance. T19 consumes the interest research owned by M3.

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T19 P0 — M2.2, M2.3 | T13, T17, T18 | D/A: 1–3 motivation-based target segments, correspondence/differences, cited claims/confidence and unknown demographics; one justified target segment in demo |
| [ ] | T25 P1 — M2.4 | T19 | D/H: source/target comparison and versioned overrides; downstream artifacts invalidated on material change |
| [ ] | T28 P2 — M2.5 | T19 | N/D: audience-size adapter with population/time/coverage definitions; unknown without reliable data, no extrapolated fabricated totals |

### 9.4 M3 — Local interest and cultural research

Shared tasks: **T09 (M11)** implements M3.7 research persistence/reuse; **T24 (M8)** implements M3.4 actionable local strategy synthesis. T29 is an optional architecture enhancement, not an additional product requirement.

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T17 P0 — M3.1, M3.2 | T05, T09, T13 | D/N/A: bounded research plan/search/fetch, multiple actual source records and explicit access failures; no model-created URLs |
| [ ] | T18 P0 — M3.3 | T05, T17 | D/A/H: reviewed taxonomy/roles, candidate matching, component scores, qualitative fallback and no-match result; at least three mappings or unresolved references in demo |
| [ ] | T26 P1 — M3.5, M3.6 | T17 | D/A/H: independent-source corroboration, contradiction groups and nuanced cultural/translation review; copied sources not counted independently |
| [ ] | T29 P1 architecture enhancement — historical interest scoring | T18 | N/D: raw→normalize→score→publish pipeline, optional historical/audience connectors, formulas from §6, calibration/holdout fixtures and versioned profiles; P0 remains functional without it |

### 9.5 M4 — Creative reconstruction

Video requirements **V2/V4** belong to T31 and **V3** to T32. Shared task: **T35 (M9)** verifies the reconstructed video and implements V5 preview/download. T32 and T38 also deliver paid-placement rendering and creative variants for M10.

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T30 P0 — M4.1 | T24 | A/D: target-language headline/body/CTA with rationale, approved claims and constraints; text-only campaign produces usable copy |
| [ ] | T31 P0 — M4.2, V2, V4 | T12, T24 | A/D/H: validated scene plan with time ranges, keep/change/replace intents, audio, localized text and evidence; demo includes approved non-translation change |
| [ ] | T32 P0 — M4.3, M4.4, M10.5, V3 | T04, T30, T31; release execution after T34 | D/N: FFmpeg renderer, captions/overlays, cuts/reorder/end card, licensed voiceover and feasible text masking; translated speech and timing reviewed, unsupported edits explicit |
| [ ] | T38 P1 — M4.5, M10.7 | T30, T33 | A/D: alternate hooks/angles with hypothesis and suggested KPI; no unmeasured improvement claims |
| [ ] | T43 P2 — M4.6 | T31, T32 | N/D/H: licensed/user footage replacement, provenance/rights and render validation |
| [ ] | T44 P2 — M4.7 | T32, T35 | D/H: multi-format layout templates and independent placement QA per export |

### 9.6 M5 — Review, QA, and export

Shared task: **T35 (M9)** implements M5.5 final copy/media QA, including language, claims, overflow, assets and cultural-risk checks.

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T36 P0 — M5.1, M5.2 | T03, T24, T35 | D/UI: side-by-side original/adapted workspace, evidence links, context, progress/failure/retry, evaluations and final review; each major recommendation traceable |
| [ ] | T37 P0 — M5.3 | T35, T36 | D: HTML report + manifest + video download; all required sections and stored timestamp; repeated snapshot export reproducible |
| [ ] | T39 P1 — M5.4 | T36 | D/H: configurable granular audience/research/creative gates; baseline profile/strategy/final P0 approvals remain |
| [ ] | T40 P1 — M5.6 | T37 | D: archive manifest with MP4, subtitles, copy/report and checksums; complete package verified |

### 9.7 M6 — Source creator analogs and outreach (Bonus/P2)

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T45 P2 — M6.1–M6.4 | T17, T24 | N/D: extract/confirm source creator role; discover target-market analogs grouped as singers, YouTubers and other locally well-known people; require an easy-to-find public work email; evidence follower counts and local popularity, leaving unsupported signals unknown |
| [ ] | T46 P2 — M6.2–M6.4 | T45 | D/A: compare campaign-role fit, content style, follower count, evidenced target-country popularity and brand safety; show evidence and unknowns, with no claimed exact equivalence |
| [ ] | T47 P2 — M6.5–M6.6 | T46 | A/H: personalized outreach drafts requesting deliverables/paid usage rights; human review required; no send capability |

### 9.8 M8 — Strategic reconstruction and local market intelligence

Shared task: **T13 (M1)** implements M8.1 source persuasion analysis. T20 also supplies M10 paid-creative research; T24 combines all research into the local strategy and conversion-oriented brief.

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T20 P0 — M8.2, M10.3 | T17 | N/A/D: competitor/paid-creative comparison with full source metadata and paid/organic classification; two relevant examples or insufficient-evidence result; no performance inference |
| [ ] | T21 P0 — M8.3, M8.4 | T08, T17, T19 | D/A: motivation/objection mappings and keep/adapt/approval offer table; fabricated discount/shipping/availability rejected |
| [ ] | T22 P0 — M8.5 | T17, T20 | A/D: evidence-linked creative conventions and three supported instructions, or explicit missing evidence |
| [ ] | T24 P0 — M3.4, M8.6, M10.4 | T19–T23 | A/D/H: complete strategy/paid brief, material-change rationale/conflicts, version-bound review; drafting blocked until approved |
| [ ] | T27 P1 — M8.7 | T24, T33 | A/D/H: two or three strategic angles scored by rubric; selected tradeoffs stored, no performance forecasts |

### 9.9 M9 — Creative evaluation and refinement

T33 also implements M10.6 paid-ad evaluation; T35 implements M5.5 QA and video requirement **V5**. Evaluation precedes the bounded revision and final render/validation sequence.

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T33 P0 — M9.1, M10.6 | T30, T31 for video, T23 | D/A: seven-dimension 0–2 rubric plus paid/landing-page/policy checks with rule sources; unknowns not passes and no predicted lift |
| [ ] | T34 P0 — M9.2 | T33 | A/D: one revision when needed followed by re-evaluation; both drafts retained and unresolved issues explained; repeated revision requests rejected |
| [ ] | T35 P0 — M5.5, M9.3, V5 | T32, T34; T32 skipped for text | D/A/H: final copy/media QA, complete decode, frame checks, captions, language, claims, brand, culture and synchronization; critical defects block ready; preview/download MP4 |
| [ ] | T41 P1 — M9.4 | T36 | H/D: blinded original/literal/reconstructed review, preferences and reasons; small-sample limitations displayed |

### 9.10 M10 — Paid advertising specialization (Instagram and TikTok)

Shared implementation tasks owned by other features:

| Product requirement | Task owner | Paid-ad deliverable |
|---|---|---|
| M10.1 | T11 — M1 | Platform, placement, conversion objective, funnel stage, offer and optional landing page/performance inputs |
| M10.3 | T20 — M8 | Permitted local paid-creative research with platform/market/advertiser metadata and source evidence |
| M10.4 | T24 — M8 | Conversion-oriented creative brief with approved offer, claims and research rationale |
| M10.5 | T32 — M4 | Placement-specific video rendering and placement-appropriate copy integration |
| M10.6 | T33 — M9 | Hook, conversion clarity, credibility, landing-page and policy checks feeding revision |
| M10.7 | T38 — M4 | Alternative hooks/angles with a test hypothesis and suggested KPI |

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T23 P0 — M10.2 | T18, T19 | D/A/N: targeting suggestions separated from insight, broad option, verification status/rule evidence and restricted-attribute flags |
| [ ] | T42 P1 — M10.8 | T11, T21 | D: metric import/definitions/attribution, denominator-safe calculations and descriptive comparisons; no causal uplift claim |

**Shared release and operations tasks (P0)**

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T48 P0 — Product §5 acceptance suite | All P0 feature tasks | Execute §10 scenarios against real services and MCP; record artifacts, failures and limitations; all P0 assertions pass before claiming MVP complete |
| [ ] | T49 P0 — Observability and demo operations | T03, T05, T32, T55, T56 | Structured traces, latency/token/provider/render cost, health checks, seed/reset commands and provider failure rehearsal; no credentials/content in logs |

## 10. Verification and release evidence

Use pure unit fixtures for deterministic logic, database integration tests for ownership/state, provider contract fixtures for failure/schema paths, and live smoke tests for actual provider/MCP/media interoperability. Mock providers cannot satisfy the playable-video or live evidence acceptance checks.

| Check | Expected evidence |
|---|---|
| Organization onboarding/reuse | Register, resume, approve profile/logo, create two campaigns without re-entry; inspect exact context snapshots |
| Isolation/deletion | Two organizations cannot read/mutate each other's campaign, research, asset, export or MCP resource; queued-job deletion race passes |
| Text-only path | Submit text, edit source assumptions, approve strategy, produce target copy, rubric/revision history and downloadable report |
| Video path | Owned source with speech/text → corrected timecodes → approved plan → actual localized audio/overlay and non-translation edit → playable, decoded MP4 |
| Both platform paths | Separate Instagram and TikTok runs use selected placement rule versions and produce platform-specific copy/brief; verify mandatory selected rules |
| Evidence and research reuse | Multiple real retrieved records; at least three mappings or unresolved entries; major claims linked with retrieval dates; stale/conflicting findings visible on second run |
| Strategy completeness | Competitor, psychology, offer and creative sections present with findings or explicit unknowns; at least one justified equivalent audience segment |
| Evaluation/review | Seven rubric dimensions, one revision maximum, before/after history, final review, unresolved warnings; critical QA issue prevents ready |
| Deterministic replay | Same frozen input/config produces identical score components/gaps and report payload; model outputs reused rather than regenerated |
| Failure recovery | Timeout, blocked fetch, exhausted budget, malformed model output, failed render, duplicate task and worker restart yield actionable status without duplicate assets |
| MCP parity | Real client discovers tools and runs a campaign through review boundaries; REST and MCP enforce identical business constraints |
| Quality honesty | No invented URLs, reach/metrics or performance forecasts; source-language/baked-in text limitations, policy uncertainty and unverified targeting visible |

Performance targets are provisional: measure end-to-end text and video latency separately, plus human wait time; initial engineering targets are 5 minutes text and 10 minutes for the proposed short-video envelope under one active run. Provider measurements decide feasible limits. A timeout is a visible failure/recovery state, not permission to return a storyboard as a completed video.

Record user time saved against a manual baseline, evidence coverage (supported material claims / all material claims, with unknown count), rubric issues and local-review relevance separately. These measure workflow usefulness, not ad effectiveness. Real CTR/CVR lift requires a future controlled campaign experiment.

## 11. Suggested 24-hour delivery plan

The scope is ambitious for four engineers. Integrate a complete thin path early, then fill every P0 requirement; do not silently relabel unfinished P0 work as stretch. No historical data warehouse, automated creator outreach or multi-format rendering is required for the first demo.

| Window | Engineer A: domain/workflow | Engineer B: evidence/AI | Engineer C: media/QA | Engineer D: UI/integration |
|---|---|---|---|---|
| Hours 0–2 | Agree schemas, ownership and state; T01/T03 skeleton | Provider/evidence contracts, pilot source-access checks | Render feasibility spike on owned video, rights/fonts/voice | Onboarding/intake/review contracts and page skeletons |
| Hours 2–6 | T02, T06–T11 service paths | T05, T13, T17–T19 minimal real evidence | T04/T12 and known-plan MP4 render | Onboarding/intake/progress UI and generated client |
| Hours 6–12 | Approval/context/reuse/deletion paths | T20–T24 strategy, T30/T31 draft integration | T32/T33/T35 integration and timing/placement checks | Source editor, strategy approval and early results preview |
| Hours 12–18 | Retry/cancel/budgets/isolation | T33/T34, conflicts/unknowns and research reuse | Final revised-plan render and downloads | T36/T37 report, evidence, evaluation and final review |
| Hours 18–24 | T48/T49 integration/failure rehearsal across all workstreams | Live citations, evidence coverage and demo fixture review | Both platform paths, full decode and human playback | Text/video end-to-end rehearsal; fix acceptance failures |

At hour 2, escalate missing speech provider, source access, asset rights or render capability as concrete blockers. At hour 12, an integrated campaign must already reach a real render; otherwise record the delivery risk and reduce optional sophistication, not the playable-video acceptance requirement. Existing historical data can help, but no synthetic numbers may masquerade as live evidence.

## 12. Decisions still needed and proposed defaults

These are proposals for implementation, not changes to product approval status. Resolve provider access and demo fixtures first; the interfaces above permit work to proceed without pretending open decisions are settled.

| Product questions | Proposed technical disposition / owner |
|---|---|
| OQ-01, OQ-15 | Product + media: approve formats and proposed 60-second/100-MB, one-video/language/placement envelope; reject unsupported files explicitly |
| OQ-02 | Product: select country pair/category and owned example with at least three references; use US→Romania only if reviewed evidence supports it |
| OQ-03 | Research: define equivalence by motivation/context; qualitative P0, calibrated numeric comparisons only with valid data |
| OQ-04, OQ-16 | Research: validate search/paid-library access and permitted cached-source fallback; inaccessible sources remain unavailable |
| OQ-05, OQ-14, OQ-31 | Research + product: ratify confidence/reuse/TTL rubric; one credible applicable source permits a supported finding, independent corroboration strengthens it |
| OQ-06, OQ-21, OQ-27 | Resolved in product: actual video is P0; paid Instagram/TikTok; organization required |
| OQ-07 | Product + media: user rights attestation and licensed generic TTS; no unauthorized cloning |
| OQ-11, OQ-19 | Product: baseline profile/strategy/final review, critical-blocker readiness rule; granular stage approvals P1 |
| OQ-12 | Product: draft-only creator outreach; sending is a separate future scope with authorization and compliance design |
| OQ-13, OQ-26 | Product: workflow time/evidence/relevance metrics; heuristic evaluation and optional blinded review, no causal performance claims |
| OQ-17, OQ-30 | Product: preserve approved facts/constraints; offer changes require explicit review; campaign audience may refine ICP |
| OQ-20 | Engineering: benchmark provisional latency budgets and cap concurrency/provider cost |
| OQ-22, OQ-24 | Product + media: purchases/leads and vertical Reels/Stories/TikTok in-feed first; verify exact selected placement rules |
| OQ-25 | Product: optional supplied landing page and metric snapshot; no live ad-account integration |
| OQ-28, OQ-29, OQ-32 | Product: owner-only P0; minimum name/industry/ICP/voice/logo-or-no-logo and selected product; manual onboarding first |
| OQ-33 | Engineering + product: approve deletion SLA/production retention; implement immediate access revocation and durable cleanup |
| Additional technical decisions | Engineering: choose/pin MCP SDK/protocol/client, model/embedding/STT/TTS/search providers, embedding dimension and verified placement-rule sources; record cost/access results |

Non-goals remain organic publishing, scheduling/social management, ad buying/live account integration, guaranteed performance, automated legal certification and a large creator-contact database. Future ad-platform export has no feature-level acceptance definition in the product spec; create a separately scoped P2 task only after that contract is defined. The missing M7 identifier is preserved rather than inventing a module.
