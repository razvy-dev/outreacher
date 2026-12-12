# Alex — Contributor Tasks

Own MCP exposure, model-based analysis and generation, creative planning, the video pipeline and creative evaluation/refinement. Use deterministic tools for validation and rendering, and keep model output within the approved schemas, evidence and workflow gates.

Source of truth: [technical-spec.md](technical-spec.md), with product requirements in [product-spec.md](product-spec.md). Task IDs, priorities, completion status, dependencies and acceptance criteria below match the technical spec. `[x]` means implemented; `[ ]` means pending. Assignment of a completed task means maintenance ownership, not attribution of past work. Source-inspected implementation status does not replace runtime acceptance testing.

Each task has one accountable owner across [Sebi](sebi-tasks.md), [Alex](alex-tasks.md) and [Razvan](razvan-tasks.md). Contributors named in handoffs deliver a defined part of the owner’s task; the owner integrates it and closes the task. Every contributor implements tests and error handling for their work. Razvan coordinates architecture, shared contracts, migrations, security review and release integration as technical lead.

Allocation: **17 owned tasks** — 0 implemented, 17 pending. Supporting contributions are listed separately in the handoffs and do not duplicate ownership.

## Shared infrastructure

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T02 — Actual MCP adapter and authentication | T01 | Discover/call tools with a real client; schema validation, scoped credentials, resource reads and approval-tool exclusion verified; pin compatible SDK/protocol/auth configuration |

## M11 — Accounts, organization onboarding and reusable knowledge

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T14 P1 — M11.8 | T05, T06 | N/A/H: website/guideline candidate extraction; candidates never enter approved context automatically |

## M1 — Campaign ingestion and source analysis

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T12 P0 — M1.4, M1.5, V1 | T04, T05, T11 | D/N/A: transcript, scenes, pacing, text boxes, cultural-reference notes with timestamps; inspect owned sample and correct notes without losing original |
| [ ] | T13 P0 — M1.3, M2.1, M8.1 | T05, T11, T12 for video | A/D/H: source offer/persuasion/audience artifact and editor; every field labeled supplied/inferred/verified and every strategic inference linked to copy/scene |

## M2 — Demographic and audience equivalence

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T19 P0 — M2.2, M2.3 | T13, T17, T18 | D/A: 1–3 motivation-based target segments, correspondence/differences, cited claims/confidence and unknown demographics; one justified target segment in demo |

## M4 — Creative reconstruction

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T30 P0 — M4.1 | T24 | A/D: target-language headline/body/CTA with rationale, approved claims and constraints; text-only campaign produces usable copy |
| [ ] | T31 P0 — M4.2, V2, V4 | T12, T24 | A/D/H: validated scene plan with time ranges, keep/change/replace intents, audio, localized text and evidence; demo includes approved non-translation change |
| [ ] | T32 P0 — M4.3, M4.4, M10.5, V3 | T04, T30, T31; release execution after T34 | D/N: FFmpeg renderer, captions/overlays, cuts/reorder/end card, licensed voiceover and feasible text masking; translated speech and timing reviewed, unsupported edits explicit |
| [ ] | T38 P1 — M4.5, M10.7 | T30, T33 | A/D: alternate hooks/angles with hypothesis and suggested KPI; no unmeasured improvement claims |
| [ ] | T43 P2 — M4.6 | T31, T32 | N/D/H: licensed/user footage replacement, provenance/rights and render validation |
| [ ] | T44 P2 — M4.7 | T32, T35 | D/H: multi-format layout templates and independent placement QA per export |

## M6 — Influencer discovery and outreach (P0/P1)

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T47 P0 — M6.4, M6.5 | T46 | A/H: personalized outreach drafts requesting deliverables/paid usage rights; review required and no send capability in hackathon |

## M8 — Strategic reconstruction and local market intelligence

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T24 P0 — M3.4, M8.6, M10.4 | T19–T23 | A/D/H: complete strategy/paid brief, material-change rationale/conflicts, version-bound review; drafting blocked until approved |
| [ ] | T27 P1 — M8.7 | T24, T33 | A/D/H: two or three strategic angles scored by rubric; selected tradeoffs stored, no performance forecasts |

## M9 — Creative evaluation and refinement

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T33 P0 — M9.1, M10.6 | T30, T31 for video, T23 | D/A: seven-dimension 0–2 rubric plus paid/landing-page/policy checks with rule sources; unknowns not passes and no predicted lift |
| [ ] | T34 P0 — M9.2 | T33 | A/D: one revision when needed followed by re-evaluation; both drafts retained and unresolved issues explained; repeated revision requests rejected |
| [ ] | T35 P0 — M5.5, M9.3, V5 | T32, T34; T32 skipped for text | D/A/H: final copy/media QA, complete decode, frame checks, captions, language, claims, brand, culture and synchronization; critical defects block ready; preview/download MP4 |

## Dependencies and handoffs

| Work | Handoff |
|---|---|
| T02 MCP | Own the MCP adapter, real-client discovery/calls, resource interfaces and scoped tool exposure. Razvan supplies T01 contracts and reviews credential scopes, organization isolation and approval exclusion. |
| T03 bounded agent | Implement the tool-calling agent loop, model-call budget enforcement, structured outputs and stage calls as a contribution to Razvan’s T03. Razvan owns outbox, leases, retries, transitions and persisted run state. |
| T05 provider interfaces | Implement LLM, embedding, STT and TTS adapters against Razvan’s shared interfaces. Razvan owns search/fetch adapters, provenance and common provider contracts; jointly agree timeout/cost/error behavior. |
| T12/T13/T14 ingestion and extraction | Sebi supplies uploaded asset IDs and editors; Razvan supplies permitted website/document retrieval for T14. Return typed, versioned artifacts with input/timecode references, not untracked prose. |
| T19/T24 generation with retrieved context | Consume Razvan’s applicable findings, audience/interest mappings and context snapshot. Cite stored evidence IDs; do not generate URLs or overwrite retrieved facts. Sebi supplies segment/strategy views and human approval controls. |
| T20/T21/T22/T26/T46 semantic interpretation | Supply structured prompts/model calls for research extraction, psychology/convention interpretation, nuanced risk review and creator fit components. Razvan owns research quality, evidence validation and deterministic scoring. |
| T31/T32/T35 video | Agree source ranges, audio actions, caption/overlay geometry, supported edits and media errors with Sebi’s T04. Supply actual MP4/QA artifacts and preview metadata; Sebi handles UI, downloads and exports. |
| T33/T35 paid-ad checks | Razvan supplies current source-backed targeting/placement/policy rule records through T23 and research tasks. Implement the checks and expose unchecked/blocked status explicitly. |
| T47 outreach | Consume Razvan’s T45/T46 evidenced creators. Sebi builds the draft editor and human review controls; you own generation and review-gated draft behavior. |
| T48 release checks | Supply MCP interoperability, model-schema rejection, revision bounds, playable video, audio/caption synchronization and representative-frame checks. Razvan coordinates the suite. |

## Delivery order

1. Prove an owned source video can be rendered with captions, licensed voiceover and a meaningful edit. Agree edit-plan/provider contracts with the team before expanding features.
2. Deliver T02 and the T03/T05 contributions, then T12/T13 and typed outputs consumed by the UI and research pipeline.
3. Integrate T19/T24 with retrieved evidence, followed by T30/T31, T33/T34 and final T32/T35 execution. The renderer can be developed on a fixture plan before the upstream strategy is ready.
4. Complete P0 creator outreach generation/review integration in T47 and real-client end-to-end checks. Defer alternative angles, extra formats and generative footage replacement according to their P1/P2 priorities.

