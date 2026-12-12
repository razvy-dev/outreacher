# Sebi — Contributor Tasks

Own the application UI, routine CRUD, form and input validation, upload/download management, review interactions and exports. Use the contracts agreed with Razvan and Alex so screens can be built against fixtures while services are being implemented.

Source of truth: [technical-spec.md](technical-spec.md), with product requirements in [product-spec.md](product-spec.md). Task IDs, priorities, completion status, dependencies and acceptance criteria below match the technical spec. `[x]` means implemented; `[ ]` means pending. Assignment of a completed task means maintenance ownership, not attribution of past work. Source-inspected implementation status does not replace runtime acceptance testing.

Each task has one accountable owner across [Sebi](sebi-tasks.md), [Alex](alex-tasks.md) and [Razvan](razvan-tasks.md). Contributors named in handoffs deliver a defined part of the owner’s task; the owner integrates it and closes the task. Every contributor implements tests and error handling for their work. Razvan coordinates architecture, shared contracts, migrations, security review and release integration as technical lead.

Allocation: **25 owned tasks** — 13 implemented, 12 pending. Supporting contributions are listed separately in the handoffs and do not duplicate ownership.

## Shared infrastructure

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [x] | T51 P0 — User persistence and migrations | T50 | Define the SQLModel user table, database sessions, user repository and initial Alembic migration; persist unique email, password hash, active/superuser flags and creation timestamp. |
| [x] | T52 P0 — Structured API errors | T50 | Provide shared error schemas and handlers for domain, request-validation, HTTP and unexpected errors. |
| [ ] | T04 — Private assets and media infrastructure | T01 | Upload/probe/download, shared private storage, rights records and resource limits; corrupt/oversize/private foreign assets rejected |
| [x] | T54 P0 — Queued transactional email | T53 | Implement email enqueue/send tasks, SMTP configuration and password-recovery/new-account templates. |
| [x] | T56 P0 — API liveness route | T50 | Expose `/utils/health-check/` for process liveness; dependency readiness is covered by T49. |
| [x] | T57 P0 — Generated frontend API integration | T50, T52 | Configure hey-api TypeScript SDK, Zod schemas and React Query bindings, API client/error normalization, query provider and same-origin API proxy. |
| [x] | T58 P0 — Shared visual system and controls | — | Define theme/material tokens, typography, buttons, fields, select and date/time/calendar inputs, with a `/ui` showcase. |

## M11 — Accounts, organization onboarding and reusable knowledge

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [x] | T60 P0 — Account registration — M11.1 | T51, T52, T57, T58 | D: implement email/name/password signup API and UI, password hashing, input validation and duplicate-email handling. Organization creation is specified by T06. |
| [x] | T61 P0 — Sign-in, session lookup and sign-out — M11.1 | T60 | D: issue JWT sessions in HTTP-only cookies, resolve active users, clear cookies on logout, and provide login UI/auth hooks. |
| [ ] | T06 P0 — M11.1, M11.2 | T01, T60, T61 | D/H: extend signup with atomic organization/owner creation; resumable structured profile/ICP/product forms; incomplete profile blocks campaign start, optional fields remain unknown |
| [x] | T62 P0 — Password recovery and reset | T54, T61 | D: implement recovery requests, expiring reset tokens, queued recovery emails, password updates and recovery/reset UI forms. |
| [x] | T63 P0 — Current-user profile and password APIs | T61 | D: expose current-user read/update endpoints and password changes that verify the current password; scope these APIs to the account profile. |
| [ ] | T07 P0 — M11.3 | T04, T06 | D/H: brand assets, palette/fonts/voice/claims/disclaimers/prohibitions and rights; constraints exposed to creative/render/QA; unsupported assets/fonts warned |
| [x] | T64 P0 — User administration and access checks | T61 | D: implement superuser list/create/update/delete endpoints, self-or-superuser user lookup and inactive-user rejection. |
| [x] | T65 P0 — Account deletion API | T61 | D: allow current-user record deletion with superuser restrictions. Organization-wide deletion and asset cleanup are specified by T10. |
| [x] | T66 P0 — Protected account page | T57, T58, T61 | D/UI: gate the account page on authentication, show loading/error/retry states and account email, and provide logout. |
| [ ] | T15 P1 — M11.9 | T06, T10 | D/H: invitation lifecycle, roles and membership revocation; forbidden role actions rejected |

## M1 — Campaign ingestion and source analysis

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T11 P0 — M1.1, M1.2, M10.1 | T08 | D/H: project/campaign intake, original vs normalized fields, audience, platform/placement/funnel/objective/offer, optional landing page/metrics; reopen and validation test |

## M2 — Demographic and audience equivalence

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T25 P1 — M2.4 | T19 | D/H: source/target comparison and versioned overrides; downstream artifacts invalidated on material change |

## M5 — Review, QA, and export

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T36 P0 — M5.1, M5.2 | T03, T24, T35 | D/UI: side-by-side original/adapted workspace, evidence links, context, progress/failure/retry, evaluations and final review; each major recommendation traceable |
| [ ] | T37 P0 — M5.3 | T35, T36 | D: HTML report + manifest + video download; all required sections and stored timestamp; repeated snapshot export reproducible |
| [ ] | T39 P1 — M5.4 | T36 | D/H: configurable granular audience/research/creative gates; baseline profile/strategy/final P0 approvals remain |
| [ ] | T40 P1 — M5.6 | T37 | D: archive manifest with MP4, subtitles, copy/report and checksums; complete package verified |

## M9 — Creative evaluation and refinement

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T41 P1 — M9.4 | T36 | H/D: blinded original/literal/reconstructed review, preferences and reasons; small-sample limitations displayed |

## M10 — Paid advertising specialization (Instagram and TikTok)

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T42 P1 — M10.8 | T11, T21 | D: metric import/definitions/attribution, denominator-safe calculations and descriptive comparisons; no causal uplift claim |

## Dependencies and handoffs

| Work | Handoff |
|---|---|
| T04 file management | Own authenticated upload/download, storage keys, limits, metadata records and rights forms. Alex supplies media probing/codec constraints and rendering needs; Razvan reviews ownership and storage/deletion boundaries. |
| T06/T07/T11 CRUD and forms | Razvan supplies T01 schemas, organization access rules and T08 context/approval services. Build UI and ordinary persistence around those contracts. |
| T08/T10 approval and deletion UI | Contribute profile approval/version-history views, deletion request/status controls and blob cleanup integration. Razvan owns merge semantics, authorization, race safety and end-to-end deletion. |
| T12/T13/T14/T19/T24 artifact editors | Build transcript/scene/source-assumption editors, profile-candidate approval, segment display and strategy approval UI as contributions to Alex’s tasks. Alex supplies versioned artifacts and validation feedback; Razvan owns workflow transition rules. |
| T35/T36/T37 validation and delivery | Own form/schema/layout validation in the UI, playback controls, results/evidence views and reproducible export/download flows. Alex owns final media/copy QA; show its blockers without bypassing them. |
| T45/T47 creator views and outreach review | Contribute the P1 creator-profile/contact presentation to Razvan’s T45 and the P0 outreach draft editor/review controls to Alex’s T47. No sending capability is included. |
| T48 release checks | Supply UI/API workflow checks, organization onboarding/reuse, failed/pending states, permissions presentation and report/download verification. Razvan coordinates the integrated suite. |

## Delivery order

1. Agree DTOs, errors, asset limits and approval commands with Razvan and Alex. Keep generated-client changes aligned with their API changes.
2. Implement T04, T06 and T07, then T11 once the context contract is available. UI fixtures can unblock construction; only real service integration completes a task.
3. Deliver source editors and strategy approval contributions early, then T36/T37 and creator/outreach review controls. These are needed for a complete P0 flow.
4. Exercise text/video and both platform journeys with the team. Address P1 work after P0 integration; keep T45’s profile presentation at P1.

