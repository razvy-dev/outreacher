# Razvan — Contributor Tasks

Own the research/scraping adapters, evidence ingestion, knowledge bases, retrieval-augmented generation (RAG), deterministic matching/scoring and research reuse. As technical lead, also own shared architecture, durable workflow integrity, organization isolation, operational readiness and integrated acceptance.

Source of truth: [technical-spec.md](technical-spec.md), with product requirements in [product-spec.md](product-spec.md). Task IDs, priorities, completion status, dependencies and acceptance criteria below match the technical spec. `[x]` means implemented; `[ ]` means pending. Assignment of a completed task means maintenance ownership, not attribution of past work. Source-inspected implementation status does not replace runtime acceptance testing.

Each task has one accountable owner across [Sebi](sebi-tasks.md), [Alex](alex-tasks.md) and [Razvan](razvan-tasks.md). Contributors named in handoffs deliver a defined part of the owner’s task; the owner integrates it and closes the task. Every contributor implements tests and error handling for their work. Razvan coordinates architecture, shared contracts, migrations, security review and release integration as technical lead.

Allocation: **24 owned tasks** — 4 implemented, 20 pending. Supporting contributions are listed separately in the handoffs and do not duplicate ownership.

## Shared infrastructure

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [x] | T50 P0 — Modular API foundation | — | Build the FastAPI entrypoint, feature router/service/repository structure, typed response schemas and stable OpenAPI operation IDs. |
| [ ] | T01 — Contracts and persistence foundation | T50, T51, T52 | Schemas for claims/artifacts/state/errors; Alembic migrations and ownership keys; invalid cross-organization references rejected |
| [x] | T53 P0 — Background worker and scheduler wiring | T50 | Configure the Taskiq Redis broker, bounded retry middleware and worker/scheduler processes. |
| [ ] | T03 — Durable workflow and bounded agent | T01, T02, T53 | Outbox, stages, leases, budgets, retry/cancel/resume and audit trace; duplicate delivery produces one artifact and agent cannot skip gates |
| [ ] | T05 — Evidence/provider interfaces | T01 | Search/fetch/LLM/embedding/STT/TTS interfaces, provenance, source errors, schema validation and cached responses; nonexistent citation IDs rejected |
| [x] | T55 P0 — Local service orchestration and bootstrap | T51, T53 | Define frontend, API, PostgreSQL, Redis, worker, scheduler, Mailpit and optional Meilisearch services; run migrations and initial-user setup at startup. Search-engine provisioning does not include application search integration. |
| [x] | T59 P0 — Static-check and build tooling | T50 | Provide backend mypy/ty/Ruff scripts and frontend lint/build/API-generation commands. Executing release checks is covered by T48. |

## M11 — Accounts, organization onboarding and reusable knowledge

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T08 P0 — M11.4, M11.6 | T06, T07 | D: immutable approvals and context assembler; two campaigns reuse approved context, audience refinements work, conflicting mandatory facts block; prior runs unchanged |
| [ ] | T09 P0 — M11.5, M3.7 | T05, T08 | D: scoped finding storage/reuse and freshness revalidation; second campaign reuses applicable findings, stale/inapplicable data excluded; hypotheses never marked verified |
| [ ] | T10 P0 — M11.7 | T03, T04, T09 | D: tenant tests across REST/MCP/workers/download/export plus idempotent deletion; deletion races cannot resurrect assets |

## M1 — Campaign ingestion and source analysis

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T16 P2 — M1.6 | T04, T05, T11 | N/D: permitted public-ad URL import with provenance and access/rights checks; inaccessible input returns clear error |

## M2 — Demographic and audience equivalence

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T28 P2 — M2.5 | T19 | N/D: audience-size adapter with population/time/coverage definitions; unknown without reliable data, no extrapolated fabricated totals |

## M3 — Local interest and cultural research

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T17 P0 — M3.1, M3.2 | T05, T09, T13 | D/N/A: bounded research plan/search/fetch, multiple actual source records and explicit access failures; no model-created URLs |
| [ ] | T18 P0 — M3.3 | T05, T17 | D/A/H: reviewed taxonomy/roles, candidate matching, component scores, qualitative fallback and no-match result; at least three mappings or unresolved references in demo |
| [ ] | T26 P1 — M3.5, M3.6 | T17 | D/A/H: independent-source corroboration, contradiction groups and nuanced cultural/translation review; copied sources not counted independently |
| [ ] | T29 P1 architecture enhancement — historical interest scoring | T18 | N/D: raw→normalize→score→publish pipeline, optional historical/audience connectors, formulas from §6, calibration/holdout fixtures and versioned profiles; P0 remains functional without it |

## M6 — Source creator analogs and outreach (Bonus/P2)

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T45 P2 — M6.1–M6.4 | T17, T24 | N/D: extract/confirm source creator role; find target-market analogs in singer, YouTuber and other locally well-known categories; require an easy-to-find public work email; evidence follower counts and local popularity |
| [ ] | T46 P2 — M6.2–M6.4 | T45 | D/A: score role/style/follower count/local-popularity evidence/brand safety; preserve unknowns and show evidence; do not claim exact equivalence |

## M8 — Strategic reconstruction and local market intelligence

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T20 P0 — M8.2, M10.3 | T17 | N/A/D: competitor/paid-creative comparison with full source metadata and paid/organic classification; two relevant examples or insufficient-evidence result; no performance inference |
| [ ] | T21 P0 — M8.3, M8.4 | T08, T17, T19 | D/A: motivation/objection mappings and keep/adapt/approval offer table; fabricated discount/shipping/availability rejected |
| [ ] | T22 P0 — M8.5 | T17, T20 | A/D: evidence-linked creative conventions and three supported instructions, or explicit missing evidence |

## M10 — Paid advertising specialization (Instagram and TikTok)

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T23 P0 — M10.2 | T18, T19 | D/A/N: targeting suggestions separated from insight, broad option, verification status/rule evidence and restricted-attribute flags |

## Shared release and operations

| Done | Task / priority / product IDs | Depends | Implementation and acceptance |
|---|---|---|---|
| [ ] | T48 P0 — Product §5 acceptance suite | All P0 feature tasks | Execute §10 scenarios against real services and MCP; record artifacts, failures and limitations; all P0 assertions pass before claiming MVP complete |
| [ ] | T49 P0 — Observability and demo operations | T03, T05, T32, T55, T56 | Structured traces, latency/token/provider/render cost, health checks, seed/reset commands and provider failure rehearsal; no credentials/content in logs |

## Dependencies and handoffs

| Work | Handoff |
|---|---|
| T01 architecture/contracts | Define the ownership model, schemas, artifact/version lineage, shared errors and state machine. Coordinate migration ordering and approve cross-module interfaces before parallel implementation. Sebi implements feature CRUD; Alex implements model/media contracts against the shared schemas. |
| T03 durable execution | Own outbox delivery, idempotency, leases, retry/cancel/resume, stage authorization and persisted budgets. Alex contributes the bounded agent/tool loop. Both paths must enforce the same approval gates. |
| T05 adapters and evidence | Own the common contracts plus search/fetch adapters, raw response/provenance handling and permitted-source behavior. Alex contributes LLM/embedding/STT/TTS adapters. |
| T08/T09 context and RAG | Assemble immutable approved context, enforce conflicts, filter tenant/country/category/product/audience applicability and freshness, then retrieve/rank evidence with source IDs. Alex consumes the context for generation; Sebi exposes approval/history/evidence UI. Vector retrieval is optional; a separate vector database is not required. |
| T10 security and deletion | Own tenant boundary tests, worker permissions, cancellation/deletion races and complete cleanup. Sebi contributes controls and asset deletion integration; Alex removes provider/media artifacts through the same lifecycle. |
| T17–T23 research and matching | Own question/query planning, safe fetches, raw/normalized records, interest knowledge, competitor/consumer/offer/convention evidence and targeting verification. Alex supplies model-based extraction/interpretation where needed; return typed outputs for T19/T24. |
| T45/T46 creator research | Own permitted public discovery, evidence-backed profiles and deterministic score aggregation. Sebi builds P1 profile/contact presentation; Alex supplies semantic components and consumes results for T47. Missing audience demographics remain unknown. |
| T48 integration | Coordinate the shared test fixtures, cross-organization checks, text/video and both platform journeys. Sebi validates UI/CRUD/export, Alex validates MCP/generation/media, and you validate retrieval/provenance/state/recovery. |
| T49 operations | Own logs/traces, configuration/secrets handling, health/readiness, concurrency and cost limits, deployment/runbook, demo seeds and failure rehearsal; each contributor instruments their own path. |

## Delivery order

1. Resolve T01 contracts and demo/provider/source-access decisions. Define representative text/video fixtures, evidence formats and ownership rules; unblock Sebi and Alex quickly.
2. Deliver T05/T08/T09 and T03 in thin increments with Alex, then T17/T18 and research branches T20–T23. Publish applicable evidence early so generation can integrate.
3. Deliver T45/T46 alongside the core research pipeline because discovery/scoring/outreach are P0 in the current feature checklist. Preserve profile presentation as P1.
4. Complete T10, T48 and T49 across the integrated system. Treat optional connectors, long historical series and audience sizing as their specified P1/P2 work rather than prerequisites for qualitative P0 matching.

## Cross-cutting responsibilities and decisions

These responsibilities make explicit the work outside UI/CRUD, AI/video and research/RAG. They are coordination/acceptance obligations, not additional completed features.

| Responsibility | Accountable owner | Contributor / decision boundary |
|---|---|---|
| Architecture, schema/migration coordination and integration sequencing | Razvan — T01/T48 | Sebi and Alex review the interfaces they consume; each authors migrations for their own module under the agreed plan |
| Authentication/authorization, tenant isolation, privacy and deletion | Razvan — T02 review/T10 | Sebi owns account/CRUD paths; Alex owns MCP tool enforcement; user-data boundaries require integrated tests |
| Durable jobs, retry/idempotency, cancellation and recovery | Razvan — T03 | Alex contributes the agent loop; all task handlers obey the shared lifecycle |
| Deployment/configuration, secrets, provider quotas/cost and observability | Razvan — T49 | Each contributor provides configuration and diagnostics for their services; validate the demo environment before release |
| Integration tests, demo fixtures and release readiness | Razvan — T48 | Every contributor owns their component checks; release is a joint text/video/platform rehearsal |
| Pilot country/category/objective, source access and scope decisions | Razvan coordinates product-spec open questions | Obtain product-owner decisions; record assumptions and changes rather than silently changing acceptance scope |
| Asset/voice rights, offer/claim approval and retention policy | Razvan coordinates; Sebi captures the approval; Alex enforces media gates | Authorization must come from the user/rights holder or appropriate reviewer, not a developer assumption |
| Local-language/cultural review and confidence/scoring calibration | Razvan coordinates T18/T26/T29/T48; Sebi coordinates reviewer workflow T41 | A suitable target-market reviewer still needs to be identified; models cannot substitute for independent human acceptance |

All 66 technical tasks have an owner. Product decisions, rights attestations and target-market human review require named external decision-makers/reviewers before the corresponding acceptance gates can be closed. The three-person plan supersedes the older four-engineer staffing assumption in the technical spec; its 24-hour schedule is not a validated estimate for this allocation. Prioritize a complete P0 path and reassess the schedule after the first integration/render spike.

