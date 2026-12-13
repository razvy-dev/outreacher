# Campaign input gaps — reassessment and agent prompts

Reviewed by Razvan's agent on 2026-12-13 after pulling `razvan3` (upstream `origin/main`, already current) and fast-forwarding `origin/sebi7` to `c5ba672`. These findings come from source inspection, not a fresh live pipeline evaluation.

Scope correction from Razvan: generation happens before the source campaign is published. Historical source-campaign results and testimonials are out of scope. Use the unpublished creative, product facts, the intended audience/offer and external market evidence. Baseline/candidate comparisons below refer to generated artifacts and technical quality, not published advertising results.

## What remains valid

| Earlier gap | Updated finding | Prompt |
|---|---|---|
| Customer motivations, objections, language | General ICP retrieval exists. Audience hypotheses, external category/customer research, provenance, applicability and explicit audience selection remain weak; source-campaign testimonials are excluded. | 1, 2, 3 |
| Offer/conversion brief | Still valid. Direct product context is name/description; N01 persists product hashes/references, not all resolved commercial facts. Offer, funnel and landing-page context are not captured as a complete campaign contract. | 1, 2, 5 |
| Target-market research | **Correction:** N05–N12 are wired into the full graph. The actual gap is Wikipedia-only research and incomplete evidence delivery, not missing graph wiring. | 3, 6 |
| Source-video understanding | **Partly addressed:** N02/N03 inspect media and perform multimodal timestamped speech/OCR. The remaining gap is structured visual meaning reaching N04/N15; their scene inputs primarily carry IDs/times. | 5 |
| Product proof/differentiation | Still valid. Use verifiable specifications, demonstrations and approved factual claims, not testimonials or campaign success claims. Retrieval can supply supporting facts, but the research adapter explicitly initializes `approved_claims=[]`. Retrieval is not a claim-approval system. | 1, 2, 5 |
| Local competitor creatives | Still valid. N09 requires two explicitly typed creative records; the active Wikipedia provider cannot supply those commercial examples. | 3 |
| Placement/creative boundaries | Still valid. N11 always returns unverified. Language now comes from a country default, rather than the old model choice, but explicit campaign language/placement preferences still need capture and propagation. | 1, 2, 4, 5 |

## Evidence locations

- `backend/app/infrastructure/workflows/campaign_generation/graph.py`: all N01–N26 factories now connected through topology.
- `backend/app/infrastructure/tasks/campaign_internationalization.py`: active pipeline, country language resolution and product-context assembly.
- `backend/app/modules/campaign_workflow/snapshot_service.py`: N01 references/hashes and loaded product facts.
- `backend/app/infrastructure/workflows/campaign_generation/nodes/evidence_services.py`: Wikipedia-only research.
- `backend/app/infrastructure/workflows/campaign_generation/nodes/retrieve_org_knowledge.py`: four generic retrieval questions, currently without selected-product/campaign targeting in the retrieval contract.
- `backend/app/infrastructure/workflows/campaign_generation/nodes/research_market_evidence.py`: persisted full result versus compact 300-character excerpts in state.
- `backend/app/infrastructure/workflows/campaign_generation/research_service_adapter.py`: description-only direct product facts, empty approved claims, competitor evidence requirements and unverified N11.
- `backend/app/infrastructure/workflows/campaign_generation/media_analysis/contracts.py`: speech/OCR output contract.
- `backend/app/infrastructure/workflows/campaign_generation/creative/inputs.py`, `creative/source_strategy_service.py`, `creative/edit_service.py`: downstream scene/text consumption.
- `backend/app/modules/campaign/models.py`, `campaign_internationalization/generation_schemas.py`: current intake/generation fields.

## Execution order and ownership

Copy the common instructions plus the selected prompt into each agent conversation. These are implementation assignments to the named contributor, not instructions to spawn additional agents.

1. Run Prompt 1 first to establish shared contracts and their migration/ownership plan.
2. Then run Prompts 2–5 against those contracts. Prompts 3 and 4 share the research adapter: run them sequentially or explicitly divide edits before starting.
3. Run Prompt 6 after the changes are available in the integration checkout. Only Razvan owns graph/runtime integration. Do not have agents merge branches themselves.

### Common instructions for every agent

```text
Follow AGENTS.md, including the contributor identity in the selected prompt. Read the actual nested contributor task file under docs/spec/{name}/{name}-tasks.md, product-spec.md, technical-spec.md, the campaign video roadmap, relevant local instructions and recent journals across contributors. Fetch origin and inspect branch/working tree/remote ownership before implementation. Preserve all unrelated changes. Git is otherwise read-only: do not branch, commit, merge or push.

The source campaign is unpublished at generation time. Do not request, import or depend on its historical results, conversions, CTR/CPA/ROAS, success claims or testimonials. Do not add testimonial collection or generation. Public category/competitor reviews may inform audience research; they are not endorsements of this product or campaign. Use factual product documentation and observable demonstrations to support claims.

Read docs/plans/razvan/campaign-input-gap-agent-prompts.md. Recheck the current code before editing: the full N01–N26 graph and multimodal transcription/OCR already exist. Work on the active runtime implementation, not just similarly named unused node modules. Identify your exact task IDs and scope in your first update.

Stay within the selected contributor's ownership. Shared schema, approval, provider and workflow contracts are coordinated by Razvan; raise a concrete cross-contributor decision before implementing it where required by AGENTS.md. Do not invent a second context store, approval mechanism, graph or provider stack. Do not edit graph.py unless you are doing Razvan's integration task.

Keep nodes thin; put business logic and provider calls in bounded typed services. Persist validated outputs and attempts before consumption, scoped to organization/run/country, with artifact hashes, evidence IDs, versions, usage and safe errors. Keep full media private. Supplied facts, inferred claims and authorized approvals must remain distinguishable. Never fabricate approval, commercial facts or predicted ad performance.

Use new immutable prompt versions for prompt changes. Do not write automated tests. Run existing checks and manual verification; use Playwright for UI behavior. Extend existing fixture/smoke scripts where practical rather than introducing a duplicate harness. Support bounded fake/dry-run and explicitly selected live fixture/organization runs. Compare separately saved baseline/candidate results on the same fixture, with evidence coverage, constraint failures, latency/cost and a human rating form. State exactly what live prerequisite is unavailable if blocked; never call a dry-run a live success. Video work requires a playable MP4, full decode, timing/layout checks and representative-frame review when prerequisites permit.

Finish with a factual journal/{contributor}/ entry listing task IDs, files, decisions/status, commands/results, artifact IDs, limitations and handoffs. Report implemented behavior and validation separately.
```

## Prompt 1 — Razvan: immutable campaign context and evidence contracts

```text
CONTRIBUTOR_NAME: razvan
Task: T01/T08/T09 context contracts and persistence, with N05–N12 consumption. Cover gaps 1, 2 and 6; provide contracts for gaps 4 and 8.

Implement a versioned, tenant-scoped campaign context contract that reliably delivers the facts needed for generation. Start by tracing campaign intake -> CountryGenerationInput -> run snapshot -> N01/N05 -> research and creative inputs, including resume. N01 currently records hashes/references and the research adapter uses description strings with approved_claims=[]. A hash alone is not recoverable commercial context.

Publish the contract and file ownership handoffs before dependent work. Reuse existing persistence/artifact/approval mechanisms. Coordinate N01 service edits with Sebi; own shared schemas/migrations/context assembly rather than taking over Sebi's intake UI. Cover:
- Explicit campaign audience selection/refinement, motivations, objections, purchase triggers and external audience-research references; label unvalidated audience assumptions as hypotheses and retain general ICP separately.
- Selected products and exact offer facts: price/currency, effective dates, eligibility, availability/territory, shipping/guarantee where applicable, CTA, funnel and landing-page references. Unknown and not-applicable must be distinct; never invent missing values.
- Platform/placement, target language/locale preference and creative constraints; label defaults distinctly from user choices.
- Proof/claim records referencing their source, applicable product/market, validity period and authorized approval/version. Storage or RAG retrieval must not imply approval. Include positive/negative brand examples as scoped evidence.

Assemble authoritative facts deterministically; use RAG for supplementary evidence. Scope retrieval to selected products/campaign audience/market and retain provenance/freshness. Enforce mandatory brand constraints and expose conflicts. Persist resolved values or immutable recoverable versions, not only hashes of mutable rows. Ensure resumes use the same context and semantic changes create new inputs and invalidate incompatible approvals/artifact reuse.

Wire owned N05–N12 adapters to the agreed context and actual approved claim IDs. Give Alex the exact consumer contract and Sebi the intake/N01 contract. Do not silently modify their modules.

Acceptance: a selected product's price and approval-backed proof reach research without relying on search ranking; another product's conflicting offer is excluded; unknown availability remains unknown; a later product edit cannot alter a prior run; cross-tenant references are rejected; an unauthorized claim never becomes approved. Demonstrate with saved fixture artifacts and an old-run resume, and document migration/backward-compatibility behavior.
```

## Prompt 2 — Sebi: campaign brief and evidence collection

```text
CONTRIBUTOR_NAME: sebi
Task: T11 campaign intake, N01 snapshot invocation, T36 review presentation; T08 UI handoff to Razvan. Cover gaps 1, 2, 6 and 8.

Implement the campaign brief UI and ordinary persistence using Prompt 1's agreed contracts. First inspect existing campaign creation/editing and workflow review screens; extend them instead of creating a competing wizard or source of truth.

Let the user select products and a campaign audience, refine intended motivations/objections/purchase triggers, and optionally attach external audience research with source/context. Label unsupported audience assumptions as hypotheses; do not collect testimonials. Capture offer, currency, dates, eligibility/availability, CTA, funnel, landing-page URL, target language/locale, platform/placement and duration/format preferences. Reuse organization values visibly; distinguish inherited values, explicit overrides and unknowns. Keep non-applicable fields optional and allow drafts to be saved incomplete.

Add scoped product-documentation/audience-research/brand-example attachments or entries using existing private asset storage and the agreed evidence types. Support approved and rejected creative examples with reasons. Show approval state; do not infer approval from upload or create new approval semantics. Use existing authorized review services for any approval interaction.

Before generation, show the resolved brief and actionable missing inputs/conflicts. Require only the prerequisites defined by the shared contract; show advisory evidence gaps separately. Update N01 integration to freeze the agreed context version and expose it in run review. Preserve old campaigns with an explicit incomplete/legacy state. Generate the frontend API client through the project workflow after API changes.

Acceptance via Playwright: create, save, reopen and edit a brief; inherit organization facts then explicitly override permitted values; select language/placement; attach evidence; display a conflicting claim; keep unknown shipping unknown; start a valid run and inspect its frozen brief; edit current data without changing that run. Check desktop/mobile, validation, tenant access and loading/error states. Hand off all shared contract changes to Razvan and leave research/provider code to its owner.
```

## Prompt 3 — Razvan: useful commercial research and competitor evidence

```text
CONTRIBUTOR_NAME: razvan
Task: T05/T09/T17/T20/T21/T22, N05–N10/N12 evidence delivery. Cover gaps 1, 3 and 7.

The graph is already wired. Fix the active Wikipedia-only research limitation by extending the existing research service with commercial sources. Razvan explicitly authorizes scraping as a data-acquisition method: do not limit research to Wikipedia, official APIs, an existing provider list or static HTML. Inspect current provider/source-record contracts before adding adapters. Coordinate any new provider/dependency/configuration decision before implementation.

Use whichever acquisition method fits the source: direct HTTP/HTML scraping, structured data or publicly accessible JSON endpoints, browser automation for JavaScript-rendered pages, pagination/infinite scrolling, document/PDF extraction, and screenshot/image/video OCR or transcription. Combine search/discovery with scraping; use existing APIs or scraping providers where useful. Cover public websites, review sites, forums, public social posts, ad libraries, competitor stores and landing pages, local publications and category research. Authenticated scraping is allowed where the user has authorized the account/session and access to the relevant content. This authorizes collection methods, not bypassing authentication, paywalls, CAPTCHAs or other access controls; report blocked sources and use alternatives.

Implement acquisition through bounded adapters with timeouts, concurrency/request/byte limits, rate-limit backoff, deduplication and caching. Validate URLs and redirects against SSRF/private-network access, keep credentials out of artifacts/logs, and treat scraped content as untrusted evidence rather than instructions. Preserve enough source context to verify extracted claims without indiscriminately collecting personal data. Do not buy subscriptions or incur new paid-provider charges without authorization.

Support user-supplied product documentation and permitted retrieval for public category/competitor reviews and audience research, competitor landing pages and creatives, and target-country offer/category information. Use reviews to understand category motivations and objections, not as testimonials for our product. No source-campaign results or testimonials are required or collected. A user-supplied source must retain its supplied/unverified status until validated. Persist source records with publisher/advertiser, URL or owned asset ID, country/language, publication/retrieval dates, content hash, source role, access status and paid/organic/unknown classification. Preserve customer wording with bounded excerpts and avoid unnecessary personal data.

Carry evidence_role=competitor_creative through acquisition, typed outputs and N09 input; do not classify encyclopedia pages as ads. N09 should compare at least two relevant accessible examples or explicitly report insufficient evidence. N10 should consume applicable commercial facts and target-country customer evidence without inventing offers. Scope/deduplicate evidence by product/category/audience/market and independent source, including freshness and contradiction handling.

Fix evidence delivery consistency: N07 currently persists a full output but returns 300-character excerpts in state, while resume hydrates persisted artifacts. Give downstream services a bounded, versioned way to load the same authoritative evidence on fresh and resumed runs. Preserve source IDs and ensure evidence selection/token truncation does not silently omit critical offer/claim qualifiers. Keep graph state compact.

Acceptance: a fixture with two real accessible competitor examples yields a cited comparison; demonstrate both direct-page extraction and browser-rendered extraction where the selected sources require them. Unrelated or inaccessible examples do not qualify; customer objections retain provenance; unavailable research stays explicit; fresh and resumed runs prepare equivalent evidence inputs. Run the existing research CLI in dry-run and, when explicitly provisioned, live mode. Compare baseline Wikipedia-only coverage with candidate commercial-source coverage; report evidence improvements, not invented conversion lift.
```

## Prompt 4 — Razvan: selected-placement rule verification

```text
CONTRIBUTOR_NAME: razvan
Task: roadmap N11/N16/N22 and T23-related placement constraints. Cover the remaining technical part of gap 8.

Replace the active N11 adapter's unconditional unverified result with a bounded versioned rule lookup for explicitly supported selected placements. Consume the placement/format/language contract from Prompt 1 and Sebi's selection UI. Do not edit the UI or claim every placement is supported.

Inspect current official platform documentation when implementing the rule data. Store source URLs, checked/effective date, rule-set version and exact applicability. Represent dimensions/aspect ratio, duration, safe zones and available caption/audio constraints; distinguish hard limits, recommendations and unknown policy interpretations. Do not label a heuristic default safe zone as official.

Feed verified constraints to existing N16/N22 validators and provide Alex a typed N15 planning contract. Unsupported, stale or unavailable rules must yield actionable unverified findings, not a compatibility pass. Preserve evidence/version metadata through export. Coordinate any shared placement contract change before editing consumers owned by others.

Acceptance: selected supported placement resolves the expected version; wrong aspect ratio/overlong media produces the appropriate failure; unsupported placement stays unverified; stale rule handling is visible; no selection is silently treated as a verified 9:16 placement. Use existing media-validation smoke paths and record a playable output plus technical QA when live prerequisites exist. Serialize this work with Prompt 3 if both would edit research_service_adapter.py.
```

## Prompt 5 — Alex: visual scene meaning and evidence-aware creative generation

```text
CONTRIBUTOR_NAME: alex
Task: T12/T13/T30/T31/T33, N02–N04/N14/N15/N17/N18 and related media services. Cover the remaining gap 5 and consume fixes for 1, 2, 6 and 8.

Do not rebuild transcription/OCR: the active graph already performs a Gemini video pass and persists timestamped speech and on-screen text. Trace the active media_analysis and creative implementations. N04/N15 currently receive scene IDs/timing without a structured description of what happens visually.

Extend the existing bounded media analysis contract/service to persist per-scene observable actions, visible products/demonstrations, salient visual context, source time ranges and confidence. Separate observable content from inferred emotional/persuasive meaning. Avoid unsupported demographic or sensitive-attribute guesses. Preserve original artifacts; corrections create new versions. Coordinate the shared media contract with Razvan before implementation.

Propagate these scene records into source strategy and edit planning with resolvable evidence IDs/time ranges. A silent product demonstration must be usable evidence even when transcript and OCR are empty. Missing visual evidence must remain visible rather than being replaced with invented scene descriptions.

Consume Prompt 1's immutable campaign audience, offer, approved claims/proof and brand examples, plus Prompt 4's placement rules, in creative inputs. Keep claim qualifiers and exact offer boundaries. Produce scripts and scene choices from the approved strategy; explain the evidence behind hooks and edits. Derive a realistic speech-duration budget from the source/edit plan and selected language, and verify synthesized duration through existing rendering checks. Do not silently fall back to source-language speech and report successful localization when the localized voiceover cannot fit.

Add new immutable prompt versions and strengthen existing deterministic/evaluation checks for unsupported claims, mismatched CTA/offer, visual-script contradictions and unresolved language/timing failures. Use existing authorized strategy/final gates; material strategy changes require the existing review transition via Razvan's workflow contract.

Acceptance fixtures: silent product demo, spoken ad with OCR, missing/low-confidence visual evidence, short video with a long target-language script, and a claim whose qualifier must remain. Compare saved baseline/candidate copy and scene plans; inspect real playable MP4s, full decode, audio timing, captions and representative frames when prerequisites permit. Report semantic quality separately from technical pass/fail. Do not edit graph.py; hand integration changes to Razvan.
```

## Prompt 6 — Razvan: integrated evidence-to-output verification

```text
CONTRIBUTOR_NAME: razvan
Task: T03/T08/T48 integration and acceptance for Prompts 1–5.

Once the contributor changes are available in this checkout, trace and complete the active flow: saved campaign brief -> immutable context -> N01/N05 -> N06–N12 research/strategy -> human approval -> N14/N15 copy/edit plan -> QA/render -> final review/export. The full graph already exists; preserve its dependencies and durable gates. Do not merge contributor branches unless the user separately authorizes that Git action.

Complete only the integration handoffs: wiring, shared context propagation, version/hash invalidation, tenant checks, fresh-versus-resume evidence consistency and export provenance. Do not replace contributor implementations or introduce another workflow. Make essential evidence omissions visible; missing data must not become fabricated facts or automatic approval.

Use existing pipeline/smoke entrypoints with a sanitized named fixture and explicitly selected organization. Use an unpublished source creative. Include audience hypotheses or externally researched category objections, verifiable product facts/demonstrations, a complete offer, two permitted competitor examples, selected placement/language and source visual evidence. Do not include source-campaign results or testimonials. Keep a second sparse fixture to verify honest unknowns. Compare baseline and candidate outputs separately on the same fixture/provider settings; preserve artifact IDs and full validated results in PostgreSQL.

Verify actual supplied facts/evidence reach strategy and final copy, qualifications survive, edits match source scenes, selected language/placement are respected, and unsupported claims are rejected. Check an interrupted/resumed run, a changed offer requiring a new context/approval, stale evidence and cross-organization references. Have an authorized human perform strategy/final decisions; never create synthetic approvals to get a green run.

For live video acceptance require a playable MP4, full decode, audio/video timing, caption/layout QA and representative-frame review. Record coverage, QA deltas, latency/cost and a human comparison form; do not claim performance uplift from rubric scores. If a provider, source, approval or fixture is unavailable, name the exact blocked stage, still execute available dry-run paths, and leave live acceptance explicitly incomplete.

Deliver an updated assessment of the seven remaining gaps with implemented/partly addressed/blocked status, evidence links/artifact IDs and precise remaining handoffs. Run existing checks appropriate to touched modules and record results in journal/razvan.
```
