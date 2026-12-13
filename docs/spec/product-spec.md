# Campaign Rebuilding — Product Specification

> **Status:** Draft · **Target:** 24-hour hackathon, team of 4  
> **Last updated:** 2026-12-09  
> **Progress legend:** `[ ]` Not started · `[x]` Complete · `[~]` In progress (replace with `[ ]` plus status note if GitHub-compatible checkboxes are required)  
> **Priority:** P0 = demo-critical · P1 = desirable · P2 = bonus / post-MVP

## 1. Product overview

**Confirmed MVP scope:** Cross-market adaptation of paid advertising, primarily Instagram Ads and TikTok Ads. Organic content, community growth and editorial calendars are out of scope. Both text and video inputs are supported; actual video reconstruction remains P0.

**Confirmed organization scope:** Registration includes creation of an organization and its reusable business and brand profile. All campaigns belong to an organization and consume its approved context.

**Problem:** A successful advertising campaign in one country cannot reliably be reused in another by translating its words. Audience segments, interests, cultural references, creative conventions, and trusted creators differ by market.

**Solution:** Ingest an existing campaign, infer its target audience and persuasive mechanism, research an equivalent audience and cultural context in a target country, then generate locally adapted campaign assets with evidence and explanations. Optionally discover local creators and draft outreach (remains P0 to P1).

**Primary user / ICP (hypothesis):** Small-to-mid-sized brands and marketing agencies expanding proven campaigns into new countries. **Validation pending:** interview potential users and verify their current localization workflow and costs.

**North-star demo:** Given one source campaign and one target country, produce a structured, evidence-backed market adaptation brief, revised ad copy, and at least one adapted creative (including a playable reconstructed video for video inputs), with traceable rationale.

### Goals
- Preserve the original campaign's **intent and conversion objective** while adapting its local expression.
- Identify **equivalent audience motivations**, not just identical age or income brackets.
- Ground market insights in **retrieved sources**, with dates, URLs, and uncertainty.
- Keep humans in control of final claims, creatives, and publishing.

### Non-goals for hackathon
- Organic social content, automatic posting, campaign scheduling and social account management.
- Automatically buying ads or connecting to live ad accounts.
- Guaranteeing campaign performance or demographic equivalence.
- Fully automated legal/compliance certification in every jurisdiction.
- Building a large-scale influencer contact database.

## 2. Scope and priorities

| Module | P0 hackathon | P1 stretch | P2 bonus |
|---|---|---|---|
| Organization onboarding (M11) | Account, organization, ICP, brand assets, reusable context | Website-assisted enrichment | — |
| Campaign ingestion | Text and video ingestion, transcription / shot analysis | Advanced visual analysis | URL ingestion |
| Audience mapping | Source audience + target analog | Segment comparisons and confidence | Quantitative audience sizing |
| Market research | Web-backed interest/cultural findings | Multi-source corroboration | — |
| Creative reconstruction | Localized copy + storyboard + playable video render | Advanced footage replacement | Multiple platform formats |
| Validation & export | Evidence/rationale + QA + downloadable brief and video | Advanced QA and packaged assets | Ad-platform export |
| Strategic reconstruction | Competitors, psychology, offer, creative research, brief | Alternative angles | — |
| Evaluation | Rubric, bounded revision, final QA | Human comparison | — |
| Paid advertising (M10) | Platform targeting, paid creative research, conversion strategy and placement QA | Additional variants and performance-data ingestion | — |
| Influencers | — | — | Paid creator partnerships, fit scoring, outreach drafts |

## 3. End-to-end user journey

0. User registers, creates an organization, uploads brand assets, and reviews its business profile and general ICP. Returning users reuse their organization.
1. User creates an organization-scoped project and enters campaign name, source country, target country, campaign goal, and product/category.
2. User pastes a campaign brief or uploads existing copy and optionally a video/image.
3. System extracts source campaign strategy and displays editable assumptions.
4. System researches the target market and proposes equivalent audience segments.
5. System researches equivalent interests, cultural context, competitors, consumer psychology, offer suitability, and local creative conventions.
6. User reviews evidence, edits or approves the adaptation strategy.
7. System generates localized copy and creative plan; renders a reconstructed video for video inputs.
8. System evaluates the creative, performs a bounded revision, and presents outputs, evidence, uncertainties, and QA warnings for review and export.
9. (Remains P0 to P1) User finds creators and drafts personalized outreach; no emails are sent without approval.

## 4. Product requirements & feature checklist

### M11 — Accounts, organization onboarding and reusable knowledge

- [ ] **M11.1 [P0]** Register, authenticate, and create an organization with an owner membership; resume incomplete onboarding.
  - **Acceptance:** A new account cannot start a campaign until its organization has a minimum approved profile; returning users can reopen it.
- [ ] **M11.2 [P0]** Capture organization name, website, industry, description, existing markets, positioning, general ICP (demographics, motivations, interests, pain points), and product/service information.
  - **Acceptance:** Structured editable profile persists; missing optional facts are explicitly unknown.
- [ ] **M11.3 [P0]** Upload logo and brand assets; configure colors, fonts, voice, guidelines, mandatory claims/disclaimers and prohibited messaging.
  - **Acceptance:** Assets and constraints are available to copy generation, video planning, rendering and QA; unsupported fonts/assets trigger warnings.
- [ ] **M11.4 [P0]** Automatically combine approved organization profile, selected product, campaign-specific inputs and relevant market findings.
  - **Acceptance:** Two campaigns reuse the same profile without re-entry; campaign audience overrides refine general ICP; mandatory brand constraints cannot be silently overridden. Conflicting claims require review.
- [ ] **M11.5 [P0]** Persist organization-scoped market research with country, category, product/audience applicability, sources, dates, confidence and review status.
  - **Acceptance:** A second campaign can retrieve applicable findings when relevant, revalidate stale findings and research gaps; hypotheses are not stored as verified facts.
- [ ] **M11.6 [P0]** Keep a history of approved organization profiles and show which profile was used for each reconstruction.
  - **Acceptance:** Profile edits affect subsequent runs; prior outputs remain unchanged. Users can inspect the context used.
- [ ] **M11.7 [P0]** Keep each organization’s campaigns, assets and research private; allow users to delete their data.
  - **Acceptance:** Two test organizations cannot access each other's data without authorization.
- [ ] **M11.8 [P1]** Extract candidate profile fields from the organization website and uploaded brand guidelines; require approval before use.
- [ ] **M11.9 [P1]** Add team invitations and additional roles.


### M1 — Campaign ingestion and source analysis

- [ ] **M1.1 [P0]** Create project with source/target country, language, product, goal, and campaign description.
  - **Acceptance:** Required fields validate; project persists and can be reopened.
- [ ] **M1.2 [P0]** Accept original ad text, headline, CTA, and optional source audience description.
  - **Acceptance:** Original content is preserved alongside normalized fields.
- [ ] **M1.3 [P0]** Analyze offer, value proposition, intended action, tone, emotional triggers, and implied audience.
  - **Acceptance:** Output is editable, and clearly marks inferred fields.
- [ ] **M1.4 [P0]** Upload source image/video; extract metadata and transcribe speech from video.
  - **Acceptance:** Files are stored and transcript is linked to the source asset.
- [ ] **M1.5 [P0]** Analyze visual scenes, on-screen text, pacing, and cultural references.
  - **Acceptance:** Timecoded shot/scene notes are produced and can be corrected.
- [ ] **M1.6 [P2]** Import an ad from a public URL when permitted.

### M2 — Demographic and audience equivalence

- [ ] **M2.1 [P0]** Infer source audience demographics (age range, geography, purchasing power, language) and psychographics (motivations, pain points, lifestyle).
  - **Acceptance:** Each field is tagged as supplied, inferred, or externally verified.
- [ ] **M2.2 [P0]** Propose 1–3 equivalent target-market segments based on purchasing context, motivations, and behavior rather than direct demographic translation.
  - **Acceptance:** Each segment explains why it corresponds to the source segment and what differs.
- [ ] **M2.3 [P0]** Attach supporting evidence and confidence/uncertainty for market-specific claims.
  - **Acceptance:** Findings contain source URLs, dates, and a reasoned confidence label; unsupported claims are flagged.
- [ ] **M2.4 [P1]** Show a source-vs-target segment comparison and allow user overrides.
- [ ] **M2.5 [P2]** Estimate addressable audience size when reliable market data exists.

### M3 — Local interest and cultural research

- [ ] **M3.1 [P0]** Generate research questions from product category, source audience, and target market.
- [ ] **M3.2 [P0]** Retrieve publicly accessible sources on target audience interests, local competitors, trends, language, media habits, and cultural norms.
  - **Acceptance:** Research returns multiple relevant source records; inaccessible sources are not fabricated.
- [ ] **M3.3 [P0]** Map source interests/references to local equivalents and explain the relationship.
  - **Acceptance:** Every mapping includes source interest, proposed target equivalent, rationale, and evidence or an explicit unknown.
- [ ] **M3.4 [P0]** Produce an actionable local strategy brief: target segments, messaging angles, recommended references, avoidances, and channel hypotheses.
- [ ] **M3.5 [P1]** Cross-check major findings using independent sources and identify conflicting evidence.
- [ ] **M3.6 [P1]** Detect culturally risky references, sensitive claims, or translation ambiguities for human review.
- [ ] **M3.7 [P0]** Save verified research findings for reuse across campaigns, with freshness and provenance metadata.

### M4 — Creative reconstruction

- [ ] **M4.1 [P0]** Generate target-language headline, body copy, CTA, and short rationale aligned with the approved strategy.
  - **Acceptance:** Output retains campaign objective, respects user-provided constraints, and identifies unverified marketing claims.
- [ ] **M4.2 [P0]** Generate a localized storyboard or scene-by-scene edit plan for the original creative.
  - **Acceptance:** Each scene specifies keep/change/replace, suggested copy, and local adaptation rationale.
- [ ] **M4.3 [P0]** Replace text overlays and captions in an uploaded video.
  - **Acceptance:** A playable output file renders with target-language overlays, legible captions, and preserved audio/video synchronization.
- [ ] **M4.4 [P0]** Adapt voiceover/subtitles when available, with user review and licensing/consent checks.
- [ ] **M4.5 [P1]** Generate alternate hooks or creative variations for A/B testing.
- [ ] **M4.6 [P2]** Automatically replace footage or imagery using licensed or user-provided assets.
- [ ] **M4.7 [P2]** Render multiple aspect ratios and placements (e.g., 9:16, 1:1, 16:9).

### M5 — Review, QA, and export

- [ ] **M5.1 [P0]** Present original vs adapted strategy, assets, and explanations in one results view.
- [ ] **M5.2 [P0]** Link important recommendations to source evidence and label unsupported assumptions.
- [ ] **M5.3 [P0]** Export a downloadable report with campaign brief, audience mapping, interest mapping, sources, copy, and storyboard.
  - **Acceptance:** Export is reproducible and includes source links and generation timestamp.
- [ ] **M5.4 [P1]** Add review gates for demographic assumptions, research conclusions, and final creatives.
- [ ] **M5.5 [P0]** Check language consistency, claim support, text overflow, missing assets, and obvious cultural risks.
- [ ] **M5.6 [P1]** Package rendered video, subtitles, and copy in a downloadable archive.

### M6 — Source creator analogs and outreach (Bonus/P2)

- [ ] **M6.1 [P2]** Identify creators used or referenced in the source campaign and summarize their campaign role from supplied campaign materials or cited public evidence. Let the user correct or confirm the role before searching.
- [ ] **M6.2 [P2]** Find target-market analogs grouped into distinct categories: singers/musicians, YouTubers, and other locally well-known people (such as presenters, athletes, or public personalities). Compare the role and audience context rather than claiming an exact equivalent.
- [ ] **M6.3 [P2]** Include only candidates with a public work email that is easy to find on their profile or linked public business page. Rank candidates using follower count and evidenced popularity in the target country; show unknown when local popularity cannot be verified.
- [ ] **M6.4 [P2]** Display profile URLs and supporting evidence for the source role, candidate fit, follower count, local popularity, and public work email. Do not invent audience demographics.
- [ ] **M6.5 [P2]** Draft personalized outreach emails explaining the role match and campaign fit.
- [ ] **M6.6 [P2]** Require human review; respect platform rules, privacy law, and anti-spam requirements. No sending capability is included in the bonus implementation.

### M8 — Strategic reconstruction and local market intelligence

These research stages inform creative reconstruction before generation begins.

- [ ] **M8.1 [P0] Reverse-engineer the source persuasion strategy.** Extract hook, pain point, desire, emotional appeal, positioning, trust signals, conversion mechanism and brand invariants. Distinguish inferred intent from measured performance.
  - **Acceptance:** Produce a source strategy summary with evidence from input copy or timecoded scenes; identify what must remain and what may change.
- [ ] **M8.2 [P0] Research local competitors and positioning.** Retrieve relevant public competitor creatives or landing pages; compare promises, offers, messaging and differentiation.
  - **Acceptance:** Compare at least two relevant examples with source links, or explicitly report insufficient evidence. Identify one positioning opportunity; do not infer performance from ad visibility.
- [ ] **M8.3 [P0] Research local consumer psychology.** Investigate purchase motivations, objections, trust signals, price sensitivity and category-specific purchasing habits.
  - **Acceptance:** Produce actionable motivation/objection mappings, with evidence or unknown labels, and corresponding creative implications.
- [ ] **M8.4 [P0] Evaluate offer and value proposition fit.** Review pricing context, purchasing power, currency, guarantees, shipping, units, CTA and local product availability.
  - **Acceptance:** Classify each relevant offer element as keep, adapt, or needs approval; never invent discounts, guarantees or availability.
- [ ] **M8.5 [P0] Research local creative conventions.** Examine publicly available local examples for hooks, humor, register, pacing, storytelling, visuals and format conventions.
  - **Acceptance:** Translate observations into at least three concrete creative instructions when evidence supports them; distinguish observed conventions from proven effectiveness.
- [ ] **M8.6 [P0] Synthesize an adaptation strategy.** Combine audience, interests, competitor findings, consumer psychology, offer assessment and creative conventions. Resolve conflicts and prioritize changes by relevance and evidence quality.
  - **Acceptance:** Produce a creative brief containing audience, positioning, hook, message, proof, CTA, brand constraints, scene instructions and supporting evidence. Every material change has a rationale; unresolved claims remain visible.
- [ ] **M8.7 [P1] Compare alternative strategic angles before rendering.** Generate two or three distinct approaches and select using the evaluation rubric, not fabricated performance forecasts.
  - **Acceptance:** Record tradeoffs and the chosen angle.

### M9 — Creative evaluation and refinement

- [ ] **M9.1 [P0] Evaluate the draft against a structured rubric.** Assess objective alignment, audience relevance, cultural fit, persuasive clarity, differentiation, brand fidelity and evidence support on a 0–2 scale (0 = fails, 1 = partial, 2 = meets). Include reasons and specific fixes; unknown evidence is not a pass.
  - **Acceptance:** Store dimension-level results and actionable issues. Scores are heuristic, not predicted CTR or conversion rates.
- [ ] **M9.2 [P0] Run one bounded revision pass when issues are found.** Revise the copy or edit plan using evaluation feedback before final rendering; re-evaluate and preserve both versions.
  - **Acceptance:** Revision addresses identified issues or records why they remain; remaining weaknesses are visible.
- [ ] **M9.3 [P0] Validate final video and copy.** Check playability, duration, audio synchronization, caption readability, text clipping, language consistency, brand constraints and unsupported claims. Review representative frames against the approved plan.
  - **Acceptance:** Playable MP4 and copy available for download; critical defects block ready status, with actionable errors. Unresolved commercial claims require review.
- [ ] **M9.4 [P1] Independent human comparison.** Ask reviewers familiar with the target market to compare original, literal translation and reconstructed campaign without revealing generation method.
  - **Acceptance:** Record preferences and reasons; do not present small-sample feedback as statistical proof.

### P0 video reconstruction requirements

- [ ] **V1 [P0]** Accept a user-owned short MP4 with speech and/or on-screen text; extract transcript, scene timestamps and representative frames.
- [ ] **V2 [P0]** Generate a scene-by-scene adaptation plan with source time ranges, localized text, audio actions, and keep/trim/reorder/replace instructions tied to research findings.
- [ ] **V3 [P0]** Produce actual video changes: cuts/reordering where appropriate, localized captions and overlays, and translated voiceover when speech requires adaptation and rights permit. Use licensed generic voiceover rather than unauthorized voice cloning. Mask or crop source text where feasible; flag unsupported baked-in text rather than silently leaving it.
- [ ] **V4 [P0]** Support at least one meaningful non-translation creative change in the demo (e.g. a different opening hook, scene ordering, or locally relevant end card).
- [ ] **V5 [P0]** Preview and download the resulting MP4. Check playback and visual quality; failed renders are clearly identified.

Proposed MVP boundary (not yet approved): one short video, one target country/language per run, source aspect ratio preserved. Full generative scene replacement, arbitrary baked-in text removal and lip synchronization are stretch capabilities. If a source requires unsupported edits, surface the limitation explicitly.

### M10 — Paid advertising specialization (Instagram and TikTok)

- [ ] **M10.1 [P0]** Capture destination platform, placement, conversion objective, funnel stage, offer, and optional landing page and historical performance metrics.
  - **Acceptance:** Unknown inputs remain explicitly unknown; inferred funnel stage is editable; no performance metrics are invented.
- [ ] **M10.2 [P0]** Map researched audience interests to platform-specific targeting suggestions (including broad targeting where appropriate).
  - **Acceptance:** Separate audience insights from selectable targeting options; label options unverified unless checked against current platform documentation or account capabilities. Flag restricted targeting and avoid sensitive personal attributes.
- [ ] **M10.3 [P0]** Research local paid creatives using permitted sources such as Meta Ad Library and TikTok Creative Center, supplemented by local reviews and market data.
  - **Acceptance:** Record platform, market, advertiser, observed hook, offer, format, CTA, source and retrieval date; distinguish paid examples from organic content and observed patterns from measured performance. Report access failures explicitly.
- [ ] **M10.4 [P0]** Generate a conversion-oriented creative brief covering hook, problem, benefit, proof, objection handling, offer and CTA, adapted to the funnel stage and local audience.
  - **Acceptance:** Each meaningful change has a research rationale; preserve the approved offer and factual claims.
- [ ] **M10.5 [P0]** Render a platform-specific playable video for video inputs and produce placement-appropriate copy for text inputs.
  - **Acceptance:** Verify selected placement requirements, aspect ratio, duration, captions, safe zones, audio rights and CTA consistency. Proposed demo defaults: vertical 9:16 for Instagram Reels/Stories and TikTok in-feed; one selected platform per run. Do not claim universal platform compatibility.
- [ ] **M10.6 [P0]** Evaluate conversion-message clarity, opening hook, local relevance, offer credibility, landing-page consistency (if provided), and potential ad policy issues; feed defects into M9 revision.
  - **Acceptance:** Cite applicable official policy sources when available, mark unchecked items, and distinguish heuristic QA from actual platform approval or predicted CTR/ROAS.
- [ ] **M10.7 [P1]** Generate alternative hooks or creative angles for a future controlled A/B test, with a stated hypothesis and suggested KPI.
- [ ] **M10.8 [P1]** Analyze user-provided historical CTR, CPA, CVR and ROAS with definitions, time window and attribution context; use them to inform adaptation without claiming causal impact.

**Bonus creator scope:** Find target-market analogs to creators used in the source campaign for paid UGC production, sponsored creative or authorized partnership ads. Group candidates as singers/musicians, YouTubers, and other locally well-known people. Require an easily discoverable public work email; use public search results and profile/business pages, with no login-gated or access-bypassing scraping. Assess campaign-role fit, follower count, evidenced local popularity and brand safety; leave unsupported signals unknown. Outreach drafts should ask about deliverables and paid usage rights, not presume permission to run creator content as ads.

**Candidate research sources (access not yet validated):** [Meta Ad Library](https://www.facebook.com/ads/library/), [TikTok Creative Center](https://ads.tiktok.com/business/creativecenter/), [Google Trends](https://trends.google.com/), national statistics, local reviews, and official platform targeting, placement and advertising-policy documentation. Prefer permitted retrieval methods; no dependence on unrestricted scraping.

## 5. Demo acceptance test

**Given** a campaign for a clearly described product in Country A and a target Country B:

- [ ] User registers, creates an organization, saves ICP and logo, and creates two campaigns without re-entering brand context.
- [ ] Second campaign reuses relevant market research and shows the organization context used; stale findings are flagged.
- [ ] Organization isolation and brand constraint enforcement pass tests.
- [ ] User can submit a campaign and start a run through the application.
- [ ] Source audience and campaign strategy are visible and editable.
- [ ] System suggests at least one justified equivalent target segment.
- [ ] System maps at least three source interests/references to local equivalents or marks them unresolved.
- [ ] Major research claims have accessible citations and retrieval timestamps.
- [ ] System produces target-language copy and a concrete creative adaptation plan.
- [ ] Strategic brief includes competitor, consumer, offer and creative findings or explicit unknowns.
- [ ] Evaluation and revision results are visible with unresolved issues.
- [ ] User can download a report with all findings, rationale, and sources.
- [ ] Users can see reconstruction progress and receive clear explanations when a step fails.
- [ ] **P0:** A revised playable video is exported for a video input; a separate text-only run also succeeds.
- [ ] **Bonus:** At least three evidence-backed creator candidates and outreach drafts are shown.

**Quality criteria:** No invented source URLs; clearly separate facts from model inference; no unsupported precision about demographic statistics; preserve core brand/product claims; flag uncertain or legally sensitive assertions.

Additional paid-ad acceptance checks:

- [ ] User can select Instagram or TikTok as destination platform; both paths are tested.
- [ ] Output includes a platform-specific audience recommendation and conversion-oriented creative brief.
- [ ] Paid-ad research is cited or explicitly unavailable; no fabricated competitor performance.
- [ ] Video passes selected-placement quality checks; text-only campaign produces usable ad copy.
- [ ] Policy and landing-page checks report limitations; no guarantee of approval or performance.

## 6. Open questions and decisions

| ID | Question / decision | Current stance | Status |
|---|---|---|---|
| OQ-01 | What exactly is the input: ad URL, text, video, or campaign deck? | Text and video supported; exact formats and limits TBD | Partially resolved |
| OQ-02 | Which two countries and product category anchor the live demo? | Choose one high-contrast pair | Open |
| OQ-03 | What counts as an “equivalent demographic”? | Similar motivation and purchase context, not identical age | Needs validation |
| OQ-04 | Which research sources provide sufficient market evidence? | Use credible, permitted research sources | Open |
| OQ-05 | What evidence threshold qualifies a recommendation? | At least one credible source, ideally corroboration | Open |
| OQ-06 | Is video editing essential for judging or a stretch? | P0 actual video reconstruction | Resolved |
| OQ-07 | Can we reuse uploaded footage and generated assets commercially? | Require user rights/consent | Open |
| OQ-11 | Should human approval gate every research/creative step? | Review before final output and outreach | Open |
| OQ-12 | Are influencer emails drafts only or sent in-app? | Drafts only for hackathon | Provisional |
| OQ-13 | What are the success metrics beyond demo completion? | Time saved, evidence coverage, user-rated relevance | Open |
| OQ-14 | How to handle research freshness and conflicting sources? | Store dates; flag conflict; rerun stale findings | Open |

Additional open points:

| ID | Question | Proposed stance | Status |
|---|---|---|---|
| OQ-15 | Which video durations and creative changes are supported? | Short videos; captions, voiceover and scene changes | Open |
| OQ-16 | Which local competitor/creative sources are accessible? | Public ad libraries and brand pages, subject to access rules | Open |
| OQ-17 | What offer changes are authorized? | Recommendations only until user approval | Open |
| OQ-19 | What evaluation threshold blocks release? | Critical defects block; subjective weaknesses trigger revision | Provisional |
| OQ-20 | How much research and rendering latency is acceptable? | Define acceptable user waiting time | Open |

| ID | Question | Proposed stance | Status |
|---|---|---|---|
| OQ-21 | Which channels and content types? | Paid advertising, primarily Instagram and TikTok; no organic | Resolved |
| OQ-22 | Which placements and formats? | Reels/Stories and TikTok in-feed; vertical video first | Provisional |
| OQ-24 | Which conversion objectives and funnel stages are supported? | Purchases and leads first; confirm demo objective | Provisional |
| OQ-25 | Are source performance metrics and landing pages available? | Optional user inputs; no live account integration | Open |
| OQ-26 | How to validate improvement? | Expert rubric and test hypotheses; real lift requires live experiments | Open |

| ID | Question | Proposed stance | Status |
|---|---|---|---|
| OQ-27 | Organization required at registration? | Yes; shared profile for all campaigns | Resolved |
| OQ-28 | Should organizations support multiple team members at launch? | One owner first; invitations are P1 | Provisional |
| OQ-29 | Minimum onboarding fields? | Name, industry, general ICP, brand voice, logo or explicit no-logo; product context before generation | Provisional |
| OQ-30 | How to resolve conflicting context? | Campaign audience refines general ICP; approved brand constraints prevail | Provisional |
| OQ-31 | Research freshness and reuse boundaries? | Reuse only applicable, sufficiently recent findings | Open |
| OQ-32 | Website/document extraction required? | Manual onboarding P0; assisted extraction P1 | Provisional |
| OQ-33 | Data deletion and asset retention policy? | Define user-visible deletion and retention rules | Open |

## 7. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Cross-organization data leakage | Keep organization information private and verify access boundaries |
| Stale or conflicting organization context | Show approved profile history and check relevance and freshness |
| Hallucinated cultural insights | Source-backed findings, provenance, confidence labels, human review |
| Low-quality demographic proxies | Explicitly label inferred vs measured audience traits |
| Scraping blocked or prohibited | Use permitted sources and disclose unavailable evidence |
| Video pipeline takes too long | Limit supported video length and edits; storyboard alone is not P0 completion |
| Copyright and likeness concerns | Use user-owned or licensed assets; avoid unauthorized voice/face cloning |
| Inaccurate influencer audience claims | Score only observable public signals; mark audience demographics unknown |
| Sensitive personal data | Minimize collection; do not scrape private contacts; retention/deletion controls |

## 8. Progress dashboard

Update manually as features are implemented.

| Area | P0 status | P1 status | P2 status | Owner | Blockers |
|---|---|---|---|---|---|
| Organization onboarding & knowledge (M11) | Not started | Not started | Not started | TBD | Minimum profile and reuse rules |
| Campaign ingestion | Not started | Not started | Not started | TBD | Input format |
| Audience mapping | Not started | Not started | Not started | TBD | Research sources |
| Cultural research | Not started | Not started | Not started | TBD | Availability of relevant local evidence |
| Creative reconstruction | Not started | Not started | Not started | TBD | Supported edit operations and source formats |
| Review and export | Not started | Not started | — | TBD | Required output contents |
| Influencer discovery | — | — | Not started | TBD | Platform access |
| Strategic reconstruction (M8) | Not started | Not started | — | TBD | Local evidence access |
| Evaluation and refinement (M9) | Not started | Not started | — | TBD | Evaluation criteria |
| Paid advertising specialization (M10) | Not started | Not started | — | TBD | Ad-library access and placement requirements |

### Decision log

| Date | Decision | Rationale | Owner |
|---|---|---|---|
| 2026-12-09 | Evidence-backed mapping is core MVP | Distinguishes product from translation-only tools | Team |
| 2026-12-09 | Influencer discovery is P2 | Protects time for main adaptation flow | Team |
| 2026-12-09 | Support text and video inputs; actual video reconstruction is P0 | Explicit user decision | User |
| 2026-12-09 | Add strategic research and bounded evaluation | Proposed quality-focused MVP expansion | Pending team confirmation |
| 2026-12-09 | Paid advertising MVP, primarily Instagram and TikTok | Explicit user decision | User |

| 2026-12-09 | Organization onboarding and reusable profile required | Explicit user decision | User |

### Change log

- **Revision 5:** Converted to a product-only specification. Removed architecture, engineering stack, data models, API contracts, infrastructure decisions and engineering execution plan. Retained feature IDs, priorities, product acceptance criteria and progress tracking.
- **Revision 4:** Added organization onboarding and reusable knowledge.
- **Revision 3:** Focused MVP on paid Instagram and TikTok advertising.
- **Revision 2:** Added strategic research, evaluation and P0 video reconstruction.
- **Revision 1:** Initial specification.
