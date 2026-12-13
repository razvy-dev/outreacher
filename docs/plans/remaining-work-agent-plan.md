# Remaining work: agent execution plan

**Status:** proposed, generated from a full code audit
**Date:** 2026-12-12
**Baseline:** `origin/main` @ `91827ce` (local branch `sebi4`)
**Sources of truth:**
- `docs/spec/product-spec.md` (product).
- `docs/spec/technical-spec.md` (backlog T01–T66, §9).
- The contributor task files `docs/spec/{sebi,alex,razvan}/*-tasks.md`, including their "Dependencies and handoffs" tables.
- `AGENTS.md`.

**How the audit was done:** five read-only subagents ran in parallel:
- Backend foundations and infrastructure.
- The M11 organization domain.
- The campaign pipeline.
- The frontend.
- Docs, journals and ownership.

They read every module, ran `lint.sh`, `alembic heads/current`, `eslint` and `tsc` inside the running compose stack, and compared the generated client with the live OpenAPI. They also cross-checked all 51 journal entries. This plan does not change any spec checkbox. Humans tick the checkboxes after a task's acceptance evidence is recorded.

This document has four parts:
1. **What is true now:** sections 1 and 2.
2. **The decisions already taken for the agents:** section 3.
3. **The order of work:** sections 4–8.
4. **One copy-paste prompt per work package:** section 9 (P0), section 10 (bonus) and section 11 (P1/P2).

---

## 1. Audit summary

### What exists

The codebase is solid for **accounts, organization onboarding, campaign intake, a media library (shorts), creator lookup and a RAG chat over organization knowledge**. Lint and `tsc` pass on the frontend. The generated API client is in sync with the backend (93 operations on each side). No cross-organization read or write hole was found.

The product's core is **steps 3–8 of the user journey** (product spec §3): source analysis, research, audience equivalence, strategy, localized copy, scene plan, real render, evaluation, revision, QA, review and export. **None of it has code.** There is no run, stage, artifact, approval or outbox model, and no route under `/runs`, `/artifacts` or `/exports`.

### Facts that change what agents must do first

| # | Fact | Evidence |
|---|---|---|
| F1 | The running database is at `c7a3e9d1b6f4` while the code head is `ba369450abd5`. Ten tables are missing at runtime, so `/chat`, `/creators`, `/organizations/{id}/knowledge*`, `/research/*` and `/interests/*` fail. | The tables are `chat_thread`, `chat_message`, `creator`, `organization_knowledge_index`, `organization_knowledge_passage`, `source_record`, `raw_payload`, `interest_entity`, `interest_term` and `interest_role_version`. `alembic current` vs `alembic heads`; `scripts/prestart.sh` migrates only at container start. |
| F2 | `backend/scripts/lint.sh` **fails** in four places. | mypy: 24 errors in `app/infrastructure/ai/messages/*`. ty: 21 errors, mostly `app/alembic/seeders/*`. ruff: 8 errors, auto-fixable. ruff format: 12 files. |
| F3 | `ffmpeg` and `ffprobe` are not installed in the backend image, and the running image predates the `poppler-utils` change. | `backend/Dockerfile`. `generate_video` and PDF ingest cannot run in containers. |
| F4 | The OpenAI key is a placeholder or returns 401. Embeddings, chat, RAG and the role embeddings are unverified live. No ElevenLabs call has been verified live. | Journals `razvan/*organization-rag-*`, `razvan/*interest-role-embeddings*`, `alex/*t05-*`. |
| F5 | A fresh database cannot create an organization. The taxonomy seeders are manual scripts, and `seed_markets.py` downloads from GitHub. | `app/alembic/seeders/*`, `scripts/prestart.sh`. |
| F6 | Tenant isolation is enforced only in service code. There are no composite ownership constraints and no tests. `CurrentOrganization` silently picks the user's **newest** organization. | `app/api/deps.py:35-42`, `organization/repository.py:32-41`. |
| F7 | `uv` and `node` are not on the host. All checks run inside containers (see §7). | |

---

## 2. Status matrix

Owners come from the contributor task files and are **not reassigned** (decision D-01). "WP" refers to the work packages in §9–§11.

### Done tasks with caveats

| Task | Caveat | WP |
|---|---|---|
| T55 | The stack runs stale migrations and a stale image. Meilisearch has no master key and its ports are public. | W0-1b |
| T56 | The route is at `/api/v1/utils/health-check/`, not `/utils/health-check/`. | (note only) |
| T59 | The tooling exists, but the tree fails it (F2). | W0-1a |
| T62/T63 | Reset tokens are reusable until expiry. Session JWTs (8 days) are not revoked on logout or password change. | W1-2 |
| T64 | The admin "create user" email contains the plaintext password (`users/service.py:43-46`). | W0-2 |
| T65 | `DELETE /users/me` returns **500** for any user who owns an organization. The FK has no `ondelete` (`users/repository.py:30-32`). | W0-2 |

### Open tasks

| Task | Pri | Owner | Status | What exists → main gaps | WP |
|---|---|---|---|---|---|
| T01 | P0 | razvan | PARTIAL | **Exists:** the error envelope (`core/schemas.py`, `core/exceptions.py`) and `organization_id` FKs. **Gaps:** no claim, artifact or run/stage schemas; none of the stable error codes (spec L212); most core tables of spec L103-116 missing; no composite org FKs; no idempotency or base-version handling. | W1-1 |
| T02 | P0 | alex | PARTIAL | **Exists:** Streamable HTTP MCP at `/mcp` with 2 read-only knowledge tools (`infrastructure/mcp/server.py`). **Gaps:** `auth.py:57-69` accepts 8-day session JWTs; issuer and resource URLs hard-coded; metadata path 404; no tool catalog; no resources; no approval-tool exclusion; `mcp` not pinned. | W0-3, W6-2 |
| T03 | P0 | razvan | MISSING | **Exists:** only Taskiq retry middleware. **Gaps:** no outbox, leases, budgets, run states, cancel or resume. `shorts.transcribe` retries 8× (the spec says ≤3). | W2-1 |
| T04 | P0 | sebi | PARTIAL | **Exists:** streaming upload with cap and checksum, S3 worker, presigned URLs (`assets/service.py`). **Gaps:** no MIME allowlist or sniffing; no probe (duration, width and height are never set); no `asset_rights`; no `/assets/{id}/content`; no delete or list; orphan files on brand edits. | W2-2 |
| T05 | P0 | razvan | PARTIAL | **Exists:** LLM, embedding, STT and TTS adapters, and a Wikipedia adapter with provenance (`source_record`, `raw_payload`). **Gaps:** no general web search or fetch; no SSRF guard (spec L283); no cache; size cap applied after the full read; invalid citations dropped instead of rejected; no error codes. | W0-4, W2-3 |
| T06 | P0 | sebi | PARTIAL | **Exists:** setup pages, the `RequireOnboarding` gate and `/onboarding/status`. **Gaps:** signup does not create the organization atomically; `onboarding_state` is never written; campaign creation is not gated; the status checks *any* organization while writes go to the *newest*; no product step (the OQ-29 minimum). | W0-2, W1-2, W2-4 |
| T07 | P0 | sebi | PARTIAL | **Exists:** brand voice, colors, fonts, logos and guide. **Gaps:** no claims, disclaimers, prohibitions, guidelines text, `no_logo` or rights; untyped JSON; nothing downstream consumes the brand. | W1-2, W2-4 |
| T08 | P0 | razvan | MISSING | Gaps: no profile or product versions, no approval and no context assembler. Product edits mutate data that existing campaigns point at. | W2-5 |
| T09 | P0 | razvan | MISSING | Gaps: no `finding` or `finding_evidence` and no freshness or reuse. | W3-2 |
| T10 | P0 | razvan | MISSING | Gaps: soft-delete flag only. There is no deletion job, no cascade or purge, and no isolation verification. | W6-1 |
| T11 | P0 | sebi | PARTIAL | **Exists:** `CampaignInputVersion` is immutable and versioned (`campaign/models.py:38-70`). **Gaps:** **no target country or language**; no platform, placement, funnel, offer, landing page or metrics; the objective enum is event-only; the wizard's schedule and calendar steps are not persisted. | W1-2, W2-6 |
| T12 | P0 | alex | PARTIAL | **Exists:** `shorts.transcribe` stores a plain-text transcript. **Gaps:** no timecodes, scenes, frames, text boxes, probe or editable notes. | W3-6 |
| T13 | P0 | alex | MISSING | Gaps: no source analysis artifact and no supplied/inferred labels. | W3-1 |
| T17 | P0 | razvan | PARTIAL | **Exists:** Wikipedia search and fetch with provenance. **Gaps:** no research plan or sections, no web search, no findings, no budgets, no link to campaigns or runs. | W3-2 |
| T18 | P0 | razvan | PARTIAL | **Exists:** `/interests/match` with role-only cosine and threshold 0.55, labeled qualitative (`interests/service.py:112-228`). **Gaps:** draft roles are used unlabeled; versions are unordered (`repository.py:24-31`); no extraction from campaign text; no gap records; results are not persisted. | W0-4, W3-3 |
| T19 | P0 | alex | MISSING | | W3-4 |
| T20 | P0 | razvan | MISSING | | W3-5 |
| T21 | P0 | razvan | MISSING | | W3-7 |
| T22 | P0 | razvan | MISSING | | W3-5 |
| T23 | P0 | razvan | MISSING | Gaps: placement rules are not seeded anywhere. | W3-7 |
| T24 | P0 | alex | MISSING | Gaps: no strategy and no approval gate. | W3-8 |
| T30 | P0 | alex | MISSING | | W4-1 |
| T31 | P0 | alex | MISSING | Gaps: no scene-plan schema and no compiler. | W2-7, W4-4 |
| T32 | P0 | alex | PARTIAL (spike) | **Exists:** `generate_video/renderer.py` muxes 1 video with 1 audio. **Gaps:** no captions, overlays, cuts, end card or plan input. Only scripts call it. | W2-7, W4-5 |
| T33 | P0 | alex | MISSING | | W4-2 |
| T34 | P0 | alex | MISSING | | W4-2 |
| T35 | P0 | alex | MISSING | | W4-3, W4-6 |
| T36 | P0 | sebi | MISSING | Gaps: no run, results, evidence or review UI. | W2-6, W3-9, W5-1 |
| T37 | P0 | sebi | MISSING | | W5-2 |
| T45 | P0/P1 | razvan | PARTIAL | **Exists:** exact-handle Instagram and TikTok lookup using **curl_cffi TLS impersonation**, plus org-scoped CRUD. **Gaps:** no discovery and no evidence; URLs are not scheme-validated; no rate limit. | W0-4, B-1 |
| T46 | P0 | razvan | MISSING | | B-2 |
| T47 | P0 | alex | MISSING | | B-3 |
| T48 | P0 | razvan | MISSING | | W7-1 |
| T49 | P0 | razvan | MISSING | **Exists:** liveness only. **Gaps:** no readiness check, structured logs, cost or latency metrics, seed or reset commands, or rehearsal. | W6-3 |
| T14 | P1 | alex | MISSING | | P1-1 |
| T15 | P1 | sebi | MISSING | | P1-2 |
| T25 | P1 | sebi | MISSING | | P1-3 |
| T26 | P1 | razvan | MISSING | | P1-4 |
| T27 | P1 | alex | MISSING | | P1-5 |
| T29 | P1 | razvan | MISSING | | P1-6 |
| T38 | P1 | alex | MISSING | | P1-7 |
| T39 | P1 | sebi | MISSING | | P1-8 |
| T40 | P1 | sebi | MISSING | | P1-9 |
| T41 | P1 | sebi | MISSING | | P1-10 |
| T42 | P1 | sebi | MISSING | | P1-11 |
| T16 | P2 | razvan | MISSING | | P2-1 |
| T28 | P2 | razvan | MISSING | | P2-2 |
| T43 | P2 | alex | MISSING | | P2-3 |
| T44 | P2 | alex | MISSING | | P2-4 |

### Built work with no spec task ID

These are kept as they are and are not on the critical path:
- Chat (`modules/chat`).
- Meilisearch search (`modules/search`).
- Shorts CRUD (`modules/short`).
- The dashboard shell.
- The settings pages.
- Creator CRUD.

Chat's schema-validated tool loop is the reference pattern for every LLM stage.

---

## 3. Decisions taken for the agents

The user asked for every decision to be made from the documents, without asking. This table therefore **pre-raises them to Razvan**, as `AGENTS.md` requires for architecture decisions.

How the table is used:
- Agents implement the decisions as written and cite their IDs (for example "D-07") in their journal.
- Razvan can overrule any row by editing this table. Until he does, the row stands and no work blocks on it.

| ID | Decision | Basis |
|---|---|---|
| D-01 | **Ownership follows the contributor task files and their handoff tables.** The backend task owner builds the service, artifact schema and stage. Sebi builds the UI contributions: editors, approval controls, evidence and results views, downloads, and creator views. No task is reassigned. | Task files §"Dependencies and handoffs"; AGENTS.md |
| D-02 | **No automated test suites.** AGENTS.md governs agents, even though tech spec §10 and the task files mention tests. Verification has three parts: lint/tsc, manual `curl` against the running stack, and Playwright for UI. Operator scripts under `backend/scripts/` are allowed where a task requires them, because T49 explicitly asks for seed, reset and rehearsal commands; T10 and T48 also use them. Results go in the journal. | AGENTS.md "Validation and tests" |
| D-03 | **The campaign is the spec's "project".** P0 has no separate `project` table or route. | Spec L108/L222; avoids an empty layer |
| D-04 | **Every pipeline stage output is an `artifact_version` row.** Each row holds kind, `schema_version`, typed JSON payload, sha256 `content_hash`, parent IDs and source refs. Each kind has a Pydantic schema registered in one registry. There are no per-stage tables and no mutable result blob. Findings, source records, approvals, QA issues and placement rules stay relational. | Spec L110, L118 |
| D-05 | **Run states are exactly spec L80.** The stage names are `source_media`, `source_analysis`, `research`, `interest_mapping`, `audience`, `competitors`, `offer_psychology`, `creative_conventions`, `targeting`, `strategy`, `copy`, `scene_plan`, `evaluation`, `revision`, `render`, `qa` and `export`. Text runs mark `source_media`, `scene_plan` and `render` as `skipped`. | Spec L70-86 |
| D-06 | **Stable uppercase error codes go in an `ErrorCode` enum for all new code.** The codes are those of spec L212, plus `STRATEGY_APPROVAL_REQUIRED`, `PROFILE_APPROVAL_REQUIRED`, `ONBOARDING_INCOMPLETE`, `PROVIDER_NOT_CONFIGURED`, `IDEMPOTENCY_CONFLICT`, `INVALID_TRANSITION`, `CROSS_ORGANIZATION_REFERENCE`, `REVISION_LIMIT_REACHED`, `ASSET_IN_USE` and `ORGANIZATION_EXISTS`. The existing lowercase codes stay, because the frontend depends on them. | Spec L209-212 |
| D-07 | **Storage stays on the existing S3 adapter.** This supersedes the spec's "private filesystem volume". Compose gets a **MinIO** service so local runs work without cloud credentials. Downloads go through authenticated streaming at `/assets/{id}/content` with HTTP Range support. Presigned URLs remain only for in-browser preview, with a TTL of 300 s or less. | Alex journal `t04-s3-storage`; spec L107, L221 |
| D-08 | **P0 organizations have a single owner.** Each user has exactly **one active organization**, and creating a second returns `409 ORGANIZATION_EXISTS`. `organization.user_id` stays the owner. The `membership` table waits for T15 (P1). Signup accepts `organization_name` and creates the user and organization atomically. | OQ-28; spec L105; T06 |
| D-09 | **The onboarding minimum is the OQ-29 list:** name, industry, at least 1 ICP, brand voice, a logo **or** explicit `no_logo=true`, and at least 1 product. The states are `draft` → `profile_submitted` (set automatically when the minimum is met) → `approved` (a human approves an immutable profile version). Creating a campaign requires `profile_submitted` or `approved`. **Starting a run requires `approved`.** | OQ-29, OQ-11; T06, T08 |
| D-10 | **The human-only commands are: approve profile, approve strategy, approve final output, attest rights, and delete data.** Each approval is bound to a `content_hash`. Agent and MCP credentials can never create one. Granular gates are T39 (P1). | Spec L82, L200; OQ-11 |
| D-11 | **The demo media envelope:** input is mp4, mov or webm, **probed rather than judged by extension**, at most 60 s and 100 MB. Each run has one target country, language and placement. Output is one H.264/AAC MP4 that keeps the source aspect ratio, with vertical preferred. | OQ-01/15; spec L332 |
| D-12 | **Platforms and placements are `instagram_reels`, `instagram_stories` and `tiktok_in_feed`.** `CampaignObjective` gains `purchases` and `leads` (default `purchases` for paid runs) and keeps `ticket_sales`, `awareness` and `presale`. | OQ-22/24 |
| D-13 | **The demo is the team's own onboarding example:** Beach, Please! (a hip-hop festival in Costinești; source **RO/Romanian**) running an "Early bird 2027" ticket campaign adapted for **BG/Bulgarian** (prices in EUR). The paid objective is `purchases`. The interest seed has no BG entries yet, so W3-3 adds draft BG terms and roles for the demo's references. Captions must render Bulgarian Cyrillic, so fonts are checked for glyph coverage (W2-7). Any pair must still work. This supersedes the generic US→RO default of spec §12, because the team's document is more specific. | `/Users/seby/Desktop/HackatonAI/beach-please-onboarding.md` (campaign example "Early bird 2027 — Bulgaria", `target_country` BG / bg); spec §12 OQ-02 |
| D-14 | **Pin the providers already in use:** <br>• LLM: `gpt-4.1-mini` through `app/infrastructure/ai/messages` with `response_model` validation. <br>• Embeddings: `text-embedding-3-small` (1536). <br>• STT: ElevenLabs `scribe_v2` with timestamps. <br>• TTS: ElevenLabs `eleven_multilingual_v2`, **premade voices from `ELEVENLABS_VOICES` only**. Auto-adding Voice Library voices is disabled, because of licensing and no cloning (OQ-07). <br>• Web search: a new `SearchProvider` protocol, first adapter **Brave Search API** (`BRAVE_SEARCH_API_KEY`). Without a key, research records `PROVIDER_NOT_CONFIGURED` and runs on Wikipedia only. | Spec §12 "choose/pin providers" |
| D-15 | **Paid-ad and competitor research uses only publicly accessible pages and search results.** No logins and no scraping bypass. If nothing usable is found, return an explicit `insufficient_evidence` result. Performance is never inferred. | Spec T20; OQ-04/16; product §7 |
| D-16 | **Placement rules are seeded `placement_rule_version` rows for the three placements**, taken from official public help pages with a source URL and checked date. Their status is `unverified` until a human verifies them. The seeding is owned by Razvan (T23 owner; Alex's handoff says Razvan supplies source-backed rule records). | Spec L114, L296 |
| D-17 | **Budgets and freshness:** spec L94 budgets are configuration defaults (20 searches, 40 pages, 12 model calls, 3 retries, 1 revision, 1 render per worker). Freshness is 30 days for offers, trends and platform rules, and 180 days for category and cultural findings. | Spec L94, L147 |
| D-18 | **Interest scoring stays role-only and qualitative.** The calibrated threshold is 0.55, and `score_mode=qualitative` is labeled. Matches made with `draft` role versions are returned as `provisional`. Roles become `reviewed` only through a human (the target-market reviewer, prerequisite P-6). Versions are always ordered by version, highest first. | Razvan journal `interest-matching-engine`; spec L249-251 |
| D-19 | **Creators (T45–T47) are scheduled as the "Bonus" wave**, after both demo paths. Start from the creator used/referenced in the source campaign, extract and human-confirm their campaign role, then find target-market analogs grouped as singers/musicians, YouTubers and other locally well-known people. Require an easy-to-find public work email; rank by follower count and evidenced target-country popularity, marking unsupported signals unknown. Use public search results and public profile/business pages only; do not extend `curl_cffi` impersonation or bypass access controls. Outreach stays drafts only, with no send (OQ-12). | Product M6, §5, §7 |
| D-20 | **The campaign schedule proposal is not built in P0.** Scheduling is a non-goal in both specs. Remove the two non-persisted wizard steps (schedule and calendar). `campaign-calendar.tsx` stays in the tree, unreferenced. | Product non-goals; tech spec §12 last paragraph; `docs/plans/sebi/campaign-schedule-proposal.md` |
| D-21 | **Meilisearch is optional and off the critical path.** Set a master key and bind it to localhost. The app must keep working when it is down. | Tech spec L24-36; T55 |
| D-22 | **Brand JSON keys stay in English as in the code** (`hex`, `role`, `name`, `asset_id`). They get typed schemas with a `schema_version`. | Sebi journal `font-asset-link-proposal` |
| D-23 | **Campaign input versions pin a `product_version_id`.** The snapshot is created when the product is approved, or at run start. `product_id` stays for the UI. | Alex journal `campaign-model-migration`; spec L106 |
| D-24 | **Taxonomy seeders run idempotently at startup.** A network-dependent seeder logs a warning and continues when offline. | F5 |
| D-25 | **Glottocode stays the internal language key.** BCP-47 tags are derived from the language table for providers (STT, TTS and search). | Existing `language` module |
| D-26 | **MCP keeps Streamable HTTP at `/mcp`.** Session JWTs are rejected there. External agents get short-lived (15 min or less) scoped tokens from `POST /api/v1/mcp/tokens`, which requires a human session. The scopes are `org:read`, `campaign:write` and `run:execute`. No approve, attest or delete tool is ever registered. | Spec L157-200 |
| D-27 | **Rendering runs on a dedicated Taskiq queue, `render`,** served by a `render-worker` compose service with concurrency 1. | Spec L36, L94 |
| D-28 | **"Localized video" means four things:** <br>• The source speech is replaced by a licensed TTS voiceover in the target language. Source speech is muted; music is kept only when it is separable, otherwise the plan is mute/replace (L338). <br>• Target-language captions are burned in. <br>• A local end card is added. <br>• At least one non-translation edit is made (a new hook, a trim or a reorder). <br>There are no lip-sync claims. | Spec L338-340; V2–V4 |

---

## 4. External prerequisites (people, not agents)

These are inputs, not questions. Agents must not invent substitutes. When an input is missing, the agent records the gap in its journal and leaves the dependent live check unverified.

| ID | Needed input | Blocks |
|---|---|---|
| P-1 | A valid OpenAI API key in `backend/.env` | Every LLM stage (T13+), embeddings, chat and RAG |
| P-2 | An ElevenLabs key, plus `ELEVENLABS_VOICES` premade voice IDs for the target language | T12 timecoded STT, T32 voiceover |
| P-3 | S3 credentials, or use MinIO (W0-1b) | Assets reaching `ready` |
| P-4 | A Brave Search API key | Research beyond Wikipedia (T17, T20, T22, T23, B-1) |
| P-5 | An owned demo source video (60 s or less, vertical, with speech and on-screen text) and its rights attestation, plus a text-only campaign brief for the same product | W2-7, T12, the video path, T48 |
| P-6 | A named target-market (BG) reviewer for interest roles and final copy | T18 "reviewed" roles, T48 |
| P-7 | Razvan reviews §3 | Nothing blocks on it (non-blocking) |

---

## 5. Execution waves

The waves follow the spec's dependency column. Per spec §11, they reach a **thin end-to-end path early**: W2-1 ships stub stage handlers, so a run can go from `queued` to `ready` with skipped stages. Each later work package replaces one stub with real behavior.

```text
W0 Stabilize ─ all parallel, no migrations
  W0-1a lint + format only (razvan) ── runs FIRST and ALONE, it is short
        │
  then in parallel: W0-1b ops (razvan)   W0-2 M11 backend bugs (sebi)   W0-3 MCP auth (alex)
                    W0-4 creators/interests/fetch safety (razvan)       W0-5 frontend hygiene (sebi)
        │
W1 Contracts ─ serial, migration lane
  W1-1 T01 contracts + pipeline persistence (razvan) ──► W1-2 T06/T07/T11 schema (sebi)
        │
W2 Foundations ─ parallel
  W2-1 T03 workflow engine (razvan)   W2-2 T04 media/assets (sebi)   W2-3 T05 search/fetch (razvan)
  W2-4 T06/T07 onboarding (sebi)      W2-5 T08 versions/approvals/context (razvan)
  W2-6 T11 intake UI + run page shell (sebi)   W2-7 T32a known-plan renderer (alex, can start after W0-1b)
        │
W3 Analysis, research, strategy ─ lanes
  W3-6 T12 video analysis (alex) ─┐
  W3-1 T13 source analysis (alex) ┴► W3-2 T17+T09 research (razvan) ─► W3-5 T20+T22 (razvan)
                                   └► W3-3 T18 mapping (razvan) ─► W3-4 T19 segments (alex)
                                         W3-7 T21+T23+placement rules (razvan, after W3-2/W3-4)
                                         ─► W3-8 T24 strategy + gate (alex)
  W3-9 UI: profile approval, source editor, research, segments, strategy approval (sebi, follows each backend WP)
        │
W4 Creative + evaluation
  Text track:  W4-1 T30 copy ─► W4-2 T33+T34 rubric/revision ─► W4-3 T35a copy QA ⇒ TEXT PATH DONE
  Video track: W4-4 T31 scene plan ─► W4-5 T32 render stage ─► W4-6 T35b media QA ⇒ VIDEO PATH DONE
        │
W5 Review + export: W5-1 T36 results workspace (sebi) ─► W5-2 T37 export (sebi)
W6 Hardening (parallel): W6-1 T10 deletion/isolation (razvan)  W6-2 T02 MCP catalog (alex)  W6-3 T49 ops (razvan)
W7 Release: W7-1 T48 acceptance run (razvan + sebi + alex)
Bonus B (after W4): B-1 T45, B-2 T46 (razvan), B-3 T47 (alex), B-4 creator/outreach UI (sebi)
P1/P2 backlog: after W7, or in idle lanes once the owner's P0 WPs are done
```

**Critical path.** Two lines lead to the release:
- **Text path:** W0-1a → W0-1b → W1-1 → W1-2 → W2-1 → W3-1 → W3-2 → W3-7 → W3-8 → W4-1 → W4-2 → W4-3.
- **Video path:** W2-7 + W3-6 → W4-4 → W4-5 → W4-6.

Both lines then pass through W5 → W7.

**Parallel-safety rules**
1. **Migration lane:** only one work package that adds an Alembic revision may be in flight at a time. The order is W1-1 → W1-2 → (W6-1 if it needs FK changes) → others as needed. Before you create a revision, run `alembic heads`; there must be exactly one head.
2. **Hotspot files** must get small, append-only edits, and only one agent may hold each at a time:
   - `backend/app/api/router.py`
   - `backend/app/alembic/env.py`
   - `compose.yaml`
   - `backend/pyproject.toml` and `uv.lock`
   - `backend/app/core/contracts.py` (after W1-1)
   - `frontend/src/lib/api/generated/**`: regenerate with the §7 command (it sets `OPENAPI_INPUT`) only after the backend change is in place, and never in two agents at once.
3. Each pipeline stage lives in its own module under `backend/app/modules/<domain>/stage.py` and registers itself with the stage registry from W2-1. Parallel stage work therefore touches disjoint files.
4. Within one checkout, run agents in parallel only when their work packages touch disjoint files. Across contributors, use separate checkouts. Humans do every git operation; agents keep git read-only (AGENTS.md).

---

## 6. How to run the agents

1. Pick the next work package whose dependencies are done (§5).
2. Paste its prompt into a fresh agent session, in the owner's checkout. Each prompt already sets `CONTRIBUTOR_NAME` and points to `AGENTS.md`, the spec lines and the journals the agent must read.
3. The agent implements, verifies against the prompt's acceptance list, and writes `journal/<owner>/<date>-<wp>-<slug>.md`.
4. The human reviews the diff and journal, commits and merges. After merging they run `docker compose exec -T backend uv run --no-sync alembic upgrade head`, then rebuild if the Dockerfile changed. Then they tick the spec checkbox, but only when every acceptance item of the spec row has evidence.
5. A UI work package (Sebi) follows the backend work package it consumes. It can start against the regenerated client as soon as the backend routes exist.

---

## 7. Agent ground rules (every prompt references this section)

**Commands.** Run from `outreacher/`. `uv` and `node` are not on the host.

| Purpose | Command |
|---|---|
| Backend lint | `docker compose exec -T backend uv run --no-sync bash scripts/lint.sh` |
| Show heads | `docker compose exec -T backend uv run --no-sync alembic heads` |
| Upgrade the database | `docker compose exec -T backend uv run --no-sync alembic upgrade head` |
| New migration | `docker compose exec -T backend uv run --no-sync alembic revision --autogenerate -m "<msg>"`, then review it by hand |
| Frontend lint | `docker compose exec -T frontend npm run lint` |
| Frontend types | `docker compose exec -T frontend npx tsc --noEmit` |
| Regenerate the client | `docker compose exec -T -e OPENAPI_INPUT=http://backend:8000/api/v1/openapi.json frontend npm run api:generate` (inside the container the config's default `127.0.0.1:8000` is not the backend) |

- Use `--no-sync` unless you deliberately changed dependencies. In that case run `uv sync` once and record it.
- `compose.yaml` bind-mounts `./backend` and `./frontend` from the checkout that started the stack. Each checkout or worktree needs its own compose stack, and you must run every `docker compose` command from the checkout you are editing. Otherwise you lint and migrate someone else's files. Running two stacks at once needs a different `COMPOSE_PROJECT_NAME` and different ports.
- Services:

| Service | Address |
|---|---|
| API | `http://localhost:8000/api/v1/...` |
| OpenAPI | `http://localhost:8000/api/v1/openapi.json` |
| UI | `http://localhost:3000` |
| Mailpit | `http://localhost:8025` |
| MinIO (after W0-1b) | `http://localhost:9001` |

**Rules**
- **Startup.** Follow the AGENTS.md startup procedure. Your task file is `docs/spec/<name>/<name>-tasks.md`; the paths AGENTS.md lists are outdated. Read every journal named in your prompt.
- **Git** stays read-only apart from `git fetch origin`. Never use destructive commands. Preserve other people's edits.
- **Backend conventions** (see `backend/AGENTS.md` and `.agents/skills/outreacher-*`):
  - Use `router → service → repository → models` with `schemas.py`.
  - Every router has `tags=[...]` and an explicit response model.
  - Raise `AppError`, with an `ErrorCode` after W1-1.
  - Use `SessionDep`, `CurrentUser` and `CurrentOrganization`.
  - Enqueue Taskiq tasks only after commit, and register new task modules in the `worker` and `scheduler` commands in `compose.yaml`.
  - Use `logging`; `print` is forbidden. Never log secrets or user content.
- **Tenancy.** Resolve the organization from the authenticated context, never from a payload alone. Every child reference must resolve inside that organization; otherwise raise `CROSS_ORGANIZATION_REFERENCE` or `NOT_FOUND`. Workers re-check the organization's deletion state before every side effect.
- **LLM output.** Use only `app/infrastructure/ai/messages` with a `response_model`. Validate the output deterministically after the call. Models never create URLs. Evidence IDs must exist and must belong to the organization; reject them otherwise. Count model calls against the run budget.
- **No automated tests** (D-02). Verify with lint and tsc, `curl` against the running stack and Playwright, and record the commands and results.
- **Frontend.**
  - Read the relevant guide in `frontend/node_modules/next/dist/docs/` before writing Next.js code.
  - Follow `frontend/DESIGN.md` and reuse the components shown at `/ui`.
  - Follow the formatting rule in `frontend/AGENTS.md`.
  - Use only the generated client, with no hand-written fetches.
  - Make loading, empty, error, partial, blocked, failed and cancelled states explicit.
- **Decisions.** The decisions in §3 are final for your task. Do not re-ask; cite their IDs. If you hit a new architectural question, take the option most consistent with the spec, record it in the journal as "raised to Razvan", and continue.
- **Done** means every acceptance item verified or explicitly marked unverified with the reason, lint and tsc green, and a journal entry in the AGENTS.md format.

---

## 8. Risks

| Risk | Mitigation |
|---|---|
| Alex owns about 13 P0 work packages on the critical path. | Start W2-7 and W3-6 as early as possible. Alex can run two agents at once on disjoint modules (`creative` vs `source_analysis`). If the path slips, others may make "small unblocking changes", which must be documented in a journal (AGENTS.md). Do not reassign tasks. |
| P-1 to P-5 are missing, so nothing can be verified live. | Agents still implement everything and verify everything that needs no provider. They record what stayed unverified. W7-1 cannot pass without the providers. |
| Parallel migrations, like the five existing merge revisions. | Migration lane rule, §5. |
| The stack drifts from the code after pulls (F1). | After every merge: `alembic upgrade head`, then rebuild if the Dockerfile changed. W6-3 adds a readiness check comparing the database revision with the code head. |
| Scope pressure. | Spec §11: do not relabel unfinished P0 as stretch. Cut sophistication, such as fewer research sections, before cutting the playable-video requirement. |

---

## 9. Work packages and agent prompts (P0)

Each prompt is self-contained. To run one, copy the fenced block into a fresh agent session. Every prompt depends on §3 (decisions) and §7 (ground rules) of this file. The agent reads them as its first step.

### Wave 0: Stabilize

#### W0-1a: Lint and format to green · razvan · T59 follow-up
**Depends on:** nothing. **Runs:** FIRST and ALONE, before every other backend W0 package. It reformats files those packages edit, and they need a green lint to pass acceptance. It is short. **Adds a migration:** no. **Hotspots:** `backend/pyproject.toml` (tool config only).

````text
CONTRIBUTOR_NAME: razvan
TASK: W0-1a in docs/plans/remaining-work-agent-plan.md: make backend/scripts/lint.sh green, with no behavior changes (follow-up to T59).

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 and §7 of docs/plans/remaining-work-agent-plan.md. The decisions are final; cite D-ids in your journal.
3. Also read journals razvan/2026-12-12-merge-alex-dev2-into-razvan2.md ("24 mypy errors in ai/messages already existed") and alex/2026-12-12-organization-rag-mcp-chat.md.

CURRENT STATE (audit at 91827ce)
- mypy: 24 errors in app/infrastructure/ai/messages/* (base.py:68,74,114,116,134; json_utils.py:43; providers/anthropic.py, openai.py, gemini.py:51,52,129,188). They are missing generic arguments, untyped functions and None-union access.
- ty: 21 errors (app/alembic/seeders/*; ai/messages/base.py:114; gemini.py:51,52,188; modules/creators/models.py:17).
- ruff: 8 fixable errors (I001 import order, UP037 quoted annotations). ruff format: 12 files.

DO
1. Fix the type errors properly, without blanket ignores. Keep runtime behavior identical.
2. If ty cannot reasonably check the alembic seeders, exclude app/alembic from ty in pyproject.toml, the same way mypy already does, and say so in the journal.
3. Run ruff check --fix and ruff format.
4. Touch nothing else. The ops work is W0-1b.

ACCEPTANCE
- `docker compose exec -T backend uv run --no-sync bash scripts/lint.sh` exits 0.
- `git diff --stat` shows only lint and format changes.
- Chat and organization knowledge endpoints still import and start (backend logs show no errors after reload).

JOURNAL: journal/razvan/<date>-w0-1a-lint-green.md
````

#### W0-1b: Ops baseline: migrations, image, seeders, MinIO, env · razvan · T55 follow-up
**Depends on:** W0-1a. **Parallel with:** W0-2 through W0-5. **Adds a migration:** no. **Hotspots:** `compose.yaml`, `backend/Dockerfile`.

````text
CONTRIBUTOR_NAME: razvan
TASK: W0-1b in docs/plans/remaining-work-agent-plan.md: ops baseline (follow-up to T55).

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 (D-07, D-21, D-24) and §7 of docs/plans/remaining-work-agent-plan.md. The decisions are final; cite D-ids in your journal.
3. Also read: technical-spec.md L24-36 and the T55 row (L364-382); journals razvan/2026-12-12-railway-docker-cache.md, alex/2026-12-12-t04-s3-storage.md, razvan/2026-12-12-merge-*.md and the W0-1a journal.

CURRENT STATE (audit at 91827ce)
- The running DB is at revision c7a3e9d1b6f4; the code head is ba369450abd5. Ten tables are missing at runtime (chat_thread, chat_message, creator, organization_knowledge_index/passage, source_record, raw_payload, interest_*). scripts/prestart.sh only migrates at container start.
- The image was built before poppler-utils was added to backend/Dockerfile. ffmpeg/ffprobe are not installed at all, but app/infrastructure/generate_video needs them.
- Taxonomy seeders (app/alembic/seeders/seed_*.py) are manual scripts, so a fresh DB cannot create an organization. seed_markets.py downloads from GitHub.
- Meilisearch runs without a master key with port 7700 published; Postgres 5432 is published on all interfaces.
- There is no local S3: assets only reach "ready" with external credentials (D-07 adds MinIO).
- .env.example uses placeholder values such as "place-your-key-here", which the code treats as configured. It lacks the MEILISEARCH_*, ASSET_* and ELEVENLABS_* settings.

DO
1. Apply migrations to the running DB and confirm `alembic current` equals `alembic heads`.
2. backend/Dockerfile: install ffmpeg (record the package version) next to poppler-utils. Rebuild and restart backend, worker and scheduler. Confirm `ffmpeg -version`, `ffprobe -version` and `pdftotext -v` work inside backend and worker.
3. Seeders (D-24): make each seeder idempotent and add one entrypoint (for example `python -m app.alembic.seeders.run_all`) called from scripts/prestart.sh after `alembic upgrade head`. It covers countries, languages, industries, markets and interests. A network-dependent seeder logs a warning and continues when offline.
4. compose.yaml:
   - Add a MinIO service with a private bucket, created idempotently by an init container, and a console on 9001.
   - Point the S3 adapter (app/infrastructure/storage/s3.py) at MinIO through settings. If the adapter has no endpoint override, add an optional S3 endpoint URL setting: a small, documented change to Alex's adapter.
   - Set the Meilisearch master key from env (MEILISEARCH_MASTER_KEY) and pass it to the backend.
   - Bind 7700, 5432 and 9000/9001 to 127.0.0.1.
5. .env.example: list every setting the code reads, leave secrets empty, add one comment line each, and add no placeholders.
6. In app/core/config.py and the provider factories, treat empty values and values starting with "place-your" as "not configured", so callers fail early with a clear message instead of getting a 401 later.

ACCEPTANCE
- lint.sh is still green.
- `alembic current` equals the head; GET /api/v1/chat/threads and /api/v1/creators no longer fail with missing-table errors.
- ffmpeg, ffprobe and pdftotext are present in the backend and worker containers.
- Fresh DB check: create a throwaway database (for example outreacher_fresh) on the same Postgres, run prestart against it with a one-off container env override, and create an organization through the API. Then drop that throwaway database. Never touch the shared DB's data.
- An asset uploaded with MinIO credentials reaches status "ready".
- Meilisearch rejects requests without the key, and search still works through the backend.

OUT OF SCOPE
Feature code. Rewriting existing migrations. Railway deploy changes, which are only noted in the journal.

JOURNAL: journal/razvan/<date>-w0-1b-ops-baseline.md
````

#### W0-2: M11 backend bug fixes · sebi · T06/T64/T65
**Depends on:** W0-1a. **Parallel with:** W0-1b, W0-3, W0-4 and W0-5 (W0-5 consumes its 409 codes). **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: sebi
TASK: W0-2 in docs/plans/remaining-work-agent-plan.md: M11 backend bug fixes (T06, T64, T65).

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/sebi/sebi-tasks.md.
2. Read §3 and §7 of the plan.
3. Also read: technical-spec.md §9.1 (L384-401) and L120; journals razvan/2026-12-12-organization-model.md, razvan/2026-12-12-icp-model.md, alex/2026-12-12-products-crud-and-org-resolution.md, sebi/2026-12-12-mandatory-onboarding-gate.md.

FIX THESE (file:line from the audit at 91827ce)
1. T65: DELETE /users/me and the superuser DELETE /users/{id} return 500 for any user who owns an organization. Cause: organization.user_id has no ondelete, and UserRepository.delete (users/repository.py:30-32) does not catch IntegrityError. Return 409 with code "user_owns_organization" and a message saying the organization must be deleted first. The real cascade arrives in W6-1/T10.
2. Deleting a product used by a campaign returns 500 (product/repository.py:82-91; the FK is in migration a8f4c2d9e1b0:73). Return 409 "product_in_use".
3. GET /icps/ without organization_id returns ICPs of soft-deleted organizations (icp/repository.py:21-33). Filter on deletion_state == ACTIVE.
4. GET /organizations/ uses model_validate instead of to_public (organization/router.py:25), so additional_language_codes is always []. Use to_public.
5. /onboarding/status says complete if ANY organization is complete (onboarding/service.py:33-39), while products, campaigns and POST /organizations/profile write to the NEWEST organization (api/deps.py:35-42, organization/repository.py:32-41). Make the status evaluate exactly the organization CurrentOrganization resolves. D-08 later enforces a single organization.
6. Input limits, enforced in Pydantic schemas (no migration):
   - ICP lists and strings, and the gender_split shape: keys from a fixed set, values 0-100 summing to 100 or empty (icp/schemas.py).
   - Product description and venue lengths.
   - A size cap on brand JSON fields.
7. N+1 queries:
   - ICP output runs 2 queries per ICP (icp/service.py:157-165); batch them.
   - Onboarding loads every ICP to count them (onboarding/service.py:56); use a COUNT.
8. T64: the admin "create user" email includes the plaintext password (users/service.py:43-46). Send a set-password link instead, reusing the password-reset token flow and the new_account template.
9. Regenerate the frontend client if any schema changed.

ACCEPTANCE (verify with curl against the running stack; record the commands)
- Deleting a user who owns an organization returns 409, not 500.
- Deleting a product used by a campaign returns 409.
- A soft-deleted organization's ICPs no longer appear in GET /icps/.
- GET /organizations/ returns additional_language_codes.
- With two organizations where only the older one is complete, /onboarding/status reports the newer, incomplete one.
- Oversized inputs return 422.
- The create-user email in Mailpit contains no password.
- lint.sh is green, and so are frontend lint and tsc if the client was regenerated.

OUT OF SCOPE
Atomic signup and the single-organization rule (W2-4). Onboarding states (W2-4/W2-5). Deletion jobs (W6-1).

JOURNAL: journal/sebi/<date>-w0-2-m11-bugfixes.md
````

#### W0-3: MCP authentication hardening · alex · T02 (part 1)
**Depends on:** W0-1a. **Parallel with:** the rest of W0. **Adds a migration:** no. **Hotspots:** `backend/pyproject.toml` and `uv.lock` (pinning `mcp`); coordinate with W0-1b.

````text
CONTRIBUTOR_NAME: alex
TASK: W0-3 in docs/plans/remaining-work-agent-plan.md: MCP authentication hardening (T02, part 1).

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 (especially D-10 and D-26) and §7 of the plan.
3. Also read: technical-spec.md §5 (L157-212) and the T02 row (L372); journal alex/2026-12-12-organization-rag-mcp-chat.md.

CURRENT STATE (audit at 91827ce)
- app/infrastructure/mcp/server.py exposes two read-only tools: organization_knowledge_status and organization_knowledge_search.
- app/infrastructure/mcp/auth.py:57-69 accepts ordinary 8-day session JWTs that have no aud claim, and grants them knowledge:read by default. Logout only clears the cookie, so these tokens cannot be revoked.
- server.py:85-86 hard-codes issuer_url and resource_server_url to localhost:8000.
- The WWW-Authenticate header points to /.well-known/oauth-protected-resource/mcp, which returns 404. The metadata is actually served under /mcp/.well-known/...
- chat/router.py:22-26 builds the MCP URL from the request Host port, which breaks behind a proxy.
- chat/service.py:219 already mints 5-minute scoped tokens internally.
- pyproject.toml has mcp>=2.3.0 (locked at 2.3.0) with no protocol revision pinned.

DO
1. Reject any bearer token at /mcp that is not an MCP token: aud must equal the configured MCP resource URL, and the token must carry an explicit scope.
2. Add POST /api/v1/mcp/tokens (D-26):
   - It requires a human cookie session and returns a token valid for 15 minutes or less.
   - The token is bound to the current organization, with scopes from {org:read, campaign:write, run:execute}. Only org:read has tools today.
   - Reuse the chat token-minting function, so both paths share one implementation.
   - Router tags=["mcp"], with an explicit response model.
3. Move issuer and resource URLs to settings (MCP_SERVER_URL, MCP_ISSUER_URL) and use them in server.py and chat/router.py.
4. Fix the protected-resource metadata path so WWW-Authenticate points to a URL that returns 200.
5. Pin mcp==2.3.0 in pyproject.toml and record the negotiated protocol revision in the journal.
6. Add an operator script, backend/scripts/mcp_smoke.py (allowed by D-02). It uses the official streamable HTTP client with a token from step 2 to initialize, list tools and call organization_knowledge_status.

ACCEPTANCE
- A session-cookie JWT used as a bearer at /mcp returns 401.
- A minted token lists the two tools; calling them for another organization's data is impossible because the organization comes from the token.
- The metadata URL from the 401 header returns 200.
- Chat still works when the OpenAI key is valid; otherwise record the provider limitation.
- lint.sh is green, and the frontend client is regenerated if OpenAPI changed.

OUT OF SCOPE
The pipeline tool catalog and resources (W6-2/T02 part 2).

JOURNAL: journal/alex/<date>-w0-3-mcp-auth.md
````

#### W0-4: Safety fixes for creators, interests and Wikipedia fetch · razvan · T45/T18/T05
**Depends on:** W0-1a. **Parallel with:** the rest of W0. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: razvan
TASK: W0-4 in docs/plans/remaining-work-agent-plan.md: safety fixes in creators (T45), interests (T18) and the Wikipedia fetch (T05).

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 (D-18, D-19) and §7 of the plan.
3. Also read: product-spec.md §7 risks; technical-spec.md L283 (fetch security) and L233-277 (interest engine); journals razvan/2026-12-12-creator-model.md, razvan/2026-12-12-interest-matching-engine.md, razvan/2026-12-12-research-fetch-layer.md.

FIX THESE (audit at 91827ce)
1. Creator search (creators/router.py:68-72):
   - Any logged-in user can trigger two outbound profile fetches (20 s each) with no organization check and no rate limit. Require CurrentOrganization.
   - Add a per-organization Redis rate limit: 10 lookups per minute, configurable.
   - Reuse a stored profile younger than 24 h instead of refetching.
2. Scraped avatar_url, bio_links and external_url are stored without validation. Keep only http and https URLs and drop everything else, so a "javascript:" URL can never be stored.
3. D-19: put curl_cffi TLS impersonation behind a setting, CREATOR_LOOKUP_IMPERSONATION, default false.
   - The default path is plain httpx with an honest User-Agent.
   - When a platform blocks the request, return AppError code "SOURCE_UNAVAILABLE" with an explanation. Never retry with impersonation unless the flag is on.
4. Interests:
   - get_role uses .first() with no version order (interests/repository.py:24-31). Order by version, highest first.
   - Add each candidate's role review_status to match results. Results based on draft roles are labeled "provisional" (D-18).
5. research/wikipedia.py checks the 512 KB cap only after reading the full body (L96, L152). Stream the response and abort at the cap.

ACCEPTANCE (curl, recorded)
- The 11th creator lookup within a minute returns 429 (or an AppError with a rate-limit code).
- A stored creator never contains a non-http(s) URL.
- With the flag false, no curl_cffi code path runs (verify through logs).
- /interests/match marks draft-based candidates as provisional, and the chosen role is the highest version.
- An oversized Wikipedia response aborts early.
- lint.sh is green.

OUT OF SCOPE
Creator discovery or scoring (B-1/B-2). Extracting interests from campaign text (W3-3).

JOURNAL: journal/razvan/<date>-w0-4-safety-fixes.md
````

#### W0-5: Frontend hygiene and removing the non-persisted wizard steps · sebi · T57/T58/T06
**Depends on:** nothing; it is frontend only, so it can run alongside W0-1a (handling the 409 codes from W0-2 is optional). **Parallel with:** all of W0. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: sebi
TASK: W0-5 in docs/plans/remaining-work-agent-plan.md: frontend hygiene, navigation, products list and dashboard summary, plus removing the non-persisted schedule and calendar wizard steps (D-20).

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/sebi/sebi-tasks.md.
2. Read §3 (D-20) and §7 of the plan.
3. Read frontend/AGENTS.md, frontend/DESIGN.md, the /ui showcase and the relevant guides in frontend/node_modules/next/dist/docs/.
4. Also read journals sebi/2026-12-12-dashboard-shell.md, sebi/2026-12-12-campaign-persistence.md, sebi/2026-12-12-new-campaign.md, alex/2026-12-12-organization-rag-mcp-chat.md ("add Chat nav link") and alex/2026-12-12-products-crud-and-org-resolution.md ("no product list UI").

DO (audit at 91827ce)
1. hooks/use-onboarding.ts:21 calls client.get on a hard-coded /api/v1/onboarding/status with a local type. Switch to the generated onboardingReadOnboardingStatus options, and delete the local type and the stale TODO.
2. components/dashboard/sidebar.tsx: add "Chat" (/dashboard/chat) and "Products" entries.
3. Create /dashboard/products, a list with edit and delete, and /dashboard/products/[productId], an edit page reusing components/products/product-form.tsx. Use the existing useProduct, update and delete hooks. Show the 409 "product_in_use" message once W0-2 lands.
4. Turn /dashboard into a summary:
   - onboarding status;
   - the latest campaigns, from the campaigns list;
   - products count;
   - a primary next action (create campaign or add product).
   Keep the sign-out in the account menu.
5. D-20: in components/campaigns/campaign-wizard.tsx, remove step 3 (schedule) and step 4 (calendar). They are UI-only and are lost on reload.
   - TOTAL_STEPS becomes 2.
   - After saving, go to /dashboard/campaigns/[campaignId].
   - Leave components/campaigns/campaign-calendar.tsx in the tree, unreferenced.
6. app/(protected)/dashboard/campaigns/[campaignId]/page.tsx:22 renders <Suspense fallback={null}>. Add a skeleton.
7. Hygiene:
   - components/settings/icp-settings.tsx:417 uses `bg-danger text-white`; use design tokens instead.
   - components/creators/creator-card.tsx:73 uses a raw <img>; switch to next/image with remotePatterns, or document why the exception stays.
   - Fix the metadata description grammar in app/layout.tsx:18.

ACCEPTANCE
- Frontend lint and `npx tsc --noEmit` are green.
- Playwright flow, with screenshots saved under output/playwright/ and listed in the journal: log in → dashboard summary → Products list → edit a product → Chat via the sidebar → New campaign completes in 2 steps → lands on the campaign page.
- No hand-written fetch remains in hooks/.

OUT OF SCOPE
New campaign fields (W2-6). The run page (W2-6). Brand or onboarding changes (W2-4).

JOURNAL: journal/sebi/<date>-w0-5-frontend-hygiene.md
````

### Wave 1: Contracts (one work package at a time, migration lane)

#### W1-1: Core contracts and pipeline persistence · razvan · T01
**Depends on:** W0-1a (green lint) and W0-1b (a migrated DB). **Parallel with:** none of the migration work. The UI-only W0 work packages can continue. **Adds a migration:** yes, the only one in flight. **Hotspots:** `alembic/env.py`, `api/router.py`, and the new `core/contracts.py`.

````text
CONTRIBUTOR_NAME: razvan
TASK: W1-1 in docs/plans/remaining-work-agent-plan.md: T01, the contracts and persistence foundation for the whole pipeline. Every later stage builds on this, so get the shapes right and keep the services thin.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 of the plan (D-03, D-04, D-05, D-06, D-10, D-23) and §7.
3. Read technical-spec.md in full ranges: L38-51 (execution boundaries), L70-95 (pipelines, states, outbox, budgets), L97-155 (data contracts, claim shape, reuse, deletion), L214-231 (REST), L279-356 (artifact sections, scene plan, rubric, export). Read under 80 lines at a time.
4. Read docs/plans/razvan/razvan-dubbed-video-prototype.md (§2-6 is your earlier design of this slice), and journals alex/2026-12-12-campaign-model-migration.md and alex/2026-12-12-organization-rag-mcp-chat.md.
5. Run `alembic heads` first. There must be exactly one head (ba369450abd5 or later).

BUILD
1. backend/app/core/contracts.py:
   - ErrorCode StrEnum (D-06 list).
   - The Claim model, exactly the spec L122-141 shape (origin supplied|extracted|inferred|computed; evidence_status supported|unsupported|conflicting|unknown; evidence_ids; confidence and confidence_reason; unknown_reason; review_status).
   - The ArtifactEnvelope (kind, schema_version, payload, content_hash = sha256 of canonical JSON with sorted keys, parent_ids, source_refs).
   - The ArtifactKind enum: source_transcript, source_scenes, source_analysis, research_plan, research_summary, interest_mapping, audience_segments, competitor_comparison, psychology_findings, offer_assessment, creative_conventions, targeting_suggestions, strategy, copy, scene_plan, evaluation, revision, render_output, qa_report, export_report, creator_candidates, creator_scores, outreach_drafts.
   - RunState (the 13 states of L80), StageStatus (pending, running, succeeded, failed, skipped), StageName (D-05).
   - validate_transition(from, to), which raises INVALID_TRANSITION.
   - AppError accepts an ErrorCode, and plain strings keep working.
2. New module backend/app/modules/run/ (models, repository, service, router, schemas) with these tables. Every table has org_id, UUID ids and UTC timestamps; durations are integer milliseconds.
   - run: campaign_id, campaign_input_version_id, state, context_snapshot JSON (immutable once set), config_versions JSON (provider, model, prompt and scoring versions), idempotency_key, budget_usage JSON, revision_count, created_by_user_id, cancelled_at, error_code, error_message.
   - run_stage: run_id, name, status, attempt, input_hash, output_artifact_ids, lease_owner, lease_expires_at, heartbeat_at, revision, error_code, error_message, started_at, finished_at. UNIQUE(run_id, name).
   - outbox_event: run_id, stage_id, operation, payload, input_hash, implementation_version, status, attempts, published_at. UNIQUE(org_id, operation, input_hash, implementation_version) per spec L91.
   - tool_call: run_id, stage_id, tool, provider, model, input_hash, output_ref, tokens_in, tokens_out, cost_estimate, latency_ms, status, error.
   - artifact_version: run_id, kind, schema_version, version, payload JSON, content_hash, parent_ids, source_refs, created_by (system, or a user id). UNIQUE(run_id, kind, version).
   - approval: subject_type (artifact|profile_version|product_version|asset_rights|deletion), subject_id, content_hash, decision, actor_user_id NOT NULL, comment.
   - qa_issue: run_id, artifact_id, severity (critical|major|minor|info), rule, location JSON, message, fix, disposition (open|resolved|accepted_warning).
3. Other tables, in the module named:
   - research: finding and finding_evidence (spec L111). finding: scope (country_code, category, product_id, audience), section, claim JSON, origin, evidence_status, confidence, review_status (draft|reviewed|rejected), freshness_class, retrieved_at, valid_until, conflict_group_id, superseded_by_id, created_in_run_id. finding_evidence: finding_id, source_record_id, excerpt, locator.
   - assets: asset_rights (asset_id, attestation_text, license, rights_holder, scope, attested_by_user_id, attested_at).
   - organization: deletion_job (target_type organization|campaign, target_id, status, steps JSON, error, requested_by_user_id, finished_at).
   - new global table placement_rule_version (platform, placement, country_code nullable, constraints JSON, source_url, checked_at, verification_status verified|unverified, version). It has no org_id.
   - export_manifest (run_id, artifact_version_ids, checksums JSON, manifest JSON, report_asset_id, video_asset_id, generated_at).
   - organization_profile_version and product_version (version, status draft|approved, snapshot JSON, content_hash, approved_by_user_id, approved_at). Add a nullable product_version_id on campaign_input_version (D-23).
4. Ownership in the database: add UNIQUE(org_id, id) on run and artifact_version. Run children reference (org_id, run_id) through composite FKs, so a cross-organization child is impossible.
5. Write ONE Alembic revision on the single head, review it by hand, register every new model in app/alembic/env.py, and upgrade the running DB.
6. Artifact schema registry: app/modules/run/artifact_registry.py with register_kind(kind, schema_version, PydanticModel) and validate(kind, payload). Kinds without a registered model are rejected on write.
7. Routes (tags=["runs"], explicit response models, organization from CurrentOrganization):
   - POST /campaigns/{id}/runs: requires an Idempotency-Key header. In ONE transaction it creates the run (queued), one run_stage per StageName (pending), and an outbox_event. It returns 202 with the run. The same key with the same body returns the same run; the same key with a different body returns IDEMPOTENCY_CONFLICT. The context snapshot is a placeholder until W2-5 swaps in the assembler. Leave a clearly named hook function for that.
   - GET /runs/{id}, GET /runs/{id}/stages, GET /runs/{id}/artifacts (paginated, filter by kind), GET /artifacts/{id}.
   - POST /artifacts/{id}/versions: a user edit creates a new version. The payload is validated by the registry, parent_ids holds the previous version, and edited fields become origin "supplied".
   - POST /artifacts/{id}/approvals: human cookie session only. The body's content_hash must equal the artifact's, otherwise STALE_VERSION.
8. Leave dispatching to W2-1. Here the outbox row is only written.

ACCEPTANCE (curl, recorded)
- alembic heads shows one head; upgrade and downgrade of the new revision both work on a throwaway DB; lint.sh is green.
- Creating a run on your own campaign returns 202 with 17 pending stages and one outbox row. Another organization's campaign returns 404.
- Idempotency: the same key and body give the same run id; the same key with a different body gives IDEMPOTENCY_CONFLICT.
- Writing an artifact of an unregistered kind fails. An edit creates version 2 with parent_ids=[v1]. Approving with a stale hash gives STALE_VERSION.
- A direct SQL insert of a run_stage whose org_id differs from its run fails on the composite FK. Do this on test data you created, then clean it up.
- The frontend client is regenerated, and frontend lint and tsc pass.

HANDOFFS (journal)
- Alex reviews the artifact kinds for T12, T13 and T30-T35.
- Sebi reviews asset_rights and the run routes for the UI.
- List every service hook that later work packages fill: the context assembler (W2-5), the stage engine (W2-1) and findings logic (W3-2).

OUT OF SCOPE
Stage execution (W2-1). Approval side effects for profiles and products (W2-5). Deletion processing (W6-1).

JOURNAL: journal/razvan/<date>-w1-1-t01-contracts.md
````

#### W1-2: Schema changes for M11 and campaign intake · sebi · T06/T07/T11 (backend)
**Depends on:** W1-1 merged and migrated. **Adds a migration:** yes. Start it only after W1-1's revision is the head.

````text
CONTRIBUTOR_NAME: sebi
TASK: W1-2 in docs/plans/remaining-work-agent-plan.md: backend schema and API changes for T06, T07 and T11 (campaign intake fields, brand constraints, product currency, auth token invalidation). Backend only; the UI comes in W2-4 and W2-6.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/sebi/sebi-tasks.md.
2. Read §3 of the plan (D-08, D-09, D-11, D-12, D-20, D-22, D-23, D-25) and §7.
3. Read technical-spec.md L103-108, the T06, T07 and T11 rows, and L285-296 (paid inputs); product-spec.md M1 (L85-97), M10 (L193-208) and M11 (L65-83).
4. Read journals alex/2026-12-12-campaign-model-migration.md, sebi/2026-12-12-campaign-persistence.md, razvan/2026-12-12-brand-model.md, sebi/2026-12-12-font-asset-link-proposal.md and razvan/2026-12-12-product-price-tiers.md. Read /Users/seby/Desktop/HackatonAI/beach-please-onboarding.md for field intent only; English code keys stay (D-22).
5. Run `alembic heads`; there must be one head, W1-1's revision.

BUILD (one Alembic revision)
1. Add to campaign_input_version (campaign/models.py:38-70):
   - target_country_code (FK country.alpha2_code) and target_language_code (FK language.glottocode).
   - platform enum (instagram, tiktok).
   - placement enum (instagram_reels, instagram_stories, tiktok_in_feed), validated against platform.
   - funnel_stage enum (awareness, consideration, conversion).
   - offer JSON, typed with a Pydantic schema and schema_version: price, currency, discount, guarantee, shipping, availability and deadline. Each one is either a value or {"unknown": true, "reason": ...}.
   - landing_page_url (http/https only).
   - metrics JSON (optional typed snapshot: period, impressions, clicks, conversions, spend, currency).
   - audience_notes text, and normalized JSON (nullable; filled later by T13).
   Validation:
   - Target country or language must differ from the source.
   - Platform and placement are required for paid runs.
   - Never add schedule or date fields (D-20).
2. CampaignObjective: add purchases and leads, keep the existing values, and alter the Postgres enum safely (D-12).
3. brand (brand/models.py:23-40): add mandatory_claims list[str], disclaimers list[str], prohibited_messaging list[str], guidelines_text, and no_logo bool (default false). Replace the free-form colors and fonts JSON with typed Pydantic schemas, with schema_version:
   - BrandColor{hex: #RRGGBB, role, name}.
   - BrandFont{name, role, asset_id?, license_note?}.
   Migrate existing rows in place and keep compatibility with the data the frontend already sends.
4. product: add currency (ISO 4217, default EUR, consistent with price tiers) and an optional purchase_url (http/https only).
5. user: add token_version int (default 0).
   - Include it in session JWTs as "tv". A mismatch returns 401.
   - Increment it on password change, password reset and logout-all.
   - Make reset tokens single-use by carrying the token_version.
   - Give session and reset JWTs a distinct "type" claim.
6. Update the services, schemas and routers for campaigns, brands, products and users to accept and return the new fields, with validation. Keep existing clients working, with new fields optional where the spec allows.
7. Regenerate the frontend client, and fix any type errors this causes in existing components. No new UI.

ACCEPTANCE (curl, recorded)
- One head; migrated; lint.sh green.
- A campaign created with the new fields returns them. Placement "tiktok_in_feed" with platform "instagram" gives 422. Target equal to source gives 422. landing_page_url "javascript:..." gives 422.
- Existing campaigns still load.
- Brand: colors with a bad hex give 422; no_logo=true is stored.
- Changing the password invalidates an old session cookie (401). A reset link works once and fails the second time.
- Frontend lint and tsc pass after regeneration.

OUT OF SCOPE
UI (W2-4, W2-6). Onboarding state logic (W2-4). Version snapshots and approvals (W2-5).

JOURNAL: journal/sebi/<date>-w1-2-m11-intake-schema.md
````

### Wave 2: Foundations (parallel, no migrations unless stated)

#### W2-1: Durable workflow engine and bounded execution · razvan · T03 (Alex contributes the agent-loop budget hooks)
**Depends on:** W1-1. **Parallel with:** W2-2 through W2-7. **Hotspots:** `compose.yaml` (task modules, render worker).

````text
CONTRIBUTOR_NAME: razvan
TASK: W2-1 in docs/plans/remaining-work-agent-plan.md: T03, the durable workflow engine. Build the outbox dispatcher, stage runner, leases, budgets, retry/cancel/resume, audit trace and approval gates. Also ship stub handlers so a thin end-to-end run works now.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 of the plan (D-04, D-05, D-10, D-17, D-27) and §7.
3. Read technical-spec.md L70-95 and L38-51, and the T03 row. Read your journal razvan/2026-12-12-asset-model.md (no outbox), alex/2026-12-12-organization-rag-mcp-chat.md (tool loop), and the W1-1 journal.
4. Read .agents/skills/outreacher-taskiq-jobs.

BUILD
1. backend/app/modules/run/stages.py — the stage registry:
   - register_stage(name: StageName, handler, applies_to: "text"|"video"|"both", requires_approval_of: ArtifactKind | None).
   - StageContext gives the handler: the run, organization, input version, context snapshot, an artifact reader/writer (validated through the artifact registry), a budget meter, a tool_call recorder, and a cancellation check.
   - The handler returns StageResult(status, output_artifact_ids, warnings).
2. backend/app/infrastructure/tasks/runs.py:
   - runs.dispatch_outbox: publishes pending outbox rows and marks each delivered. It is enqueued right after commit, and a scheduler sweep runs every minute for missed rows and expired leases.
   - runs.execute_stage(stage_id), in this order:
     a. Acquire the lease atomically: UPDATE ... WHERE lease is free or expired, RETURNING.
     b. Heartbeat while running.
     c. Check that the run is not cancelled, superseded or deleted.
     d. Run the handler.
     e. Compare the stage revision before publishing outputs.
     f. Mark the stage succeeded, failed or skipped.
     g. Enqueue the next stage(s) in the same transaction as the outbox. Research branches may run concurrently after source_analysis (spec L82).
   - Text runs skip source_media, scene_plan and render.
   - Run state follows validate_transition from core/contracts.py.
3. Gates: before a stage whose requires_approval_of is set, check for an approval whose content_hash equals the latest artifact of that kind. Without it, the run waits (for example awaiting_strategy_review), and any attempt to run the stage fails with STRATEGY_APPROVAL_REQUIRED (or the matching code). No agent or system code path can create approvals (D-10). The final gate goes from awaiting_final_review to ready.
4. Budgets (D-17), as settings with the spec L94 defaults: per-run counters in run.budget_usage for search queries, fetched pages, model calls and revisions. Exhaustion yields partial output or a reviewable failure with BUDGET_EXCEEDED. Retries count toward the budgets.
5. Retries: transient provider/network errors only, at most 3, with backoff. Schema, permission, media and policy errors fail at once with an actionable message. Also fix:
   - app/infrastructure/tasks/broker.py, where SmartRetryMiddleware retries everything.
   - tasks/shorts.py:25 (max_retries=8).
   - The email task, which has no dedupe key, so a retry can send twice.
6. Routes (tags=["runs"]):
   - POST /runs/{id}/cancel.
   - POST /runs/{id}/stages/{name}/retry: resume from a failed stage and keep successful artifacts.
   - GET /jobs/{stage_id}: job view for MCP jobs_get later.
7. Stub handlers for every StageName:
   - Most return "skipped" with reason "not implemented yet".
   - The strategy stub writes a minimal registered "strategy" artifact ({"stub": true}), so the approval gate can be exercised end to end.
   - The qa stub moves the run to awaiting_final_review.
   - Each later work package replaces exactly one stub.
8. Agent-loop contribution, coordinated with Alex per the task-file handoff: give app/infrastructure/ai/messages/tool_loop.py and base.py an optional budget meter and tool_call recorder hook, so every model call in a stage counts and is audited. Keep the change small and documented.
9. Render queue (D-27): a separate Taskiq broker/queue "render" and a compose service "render-worker" with concurrency 1. Register runs.py in the worker, scheduler and render-worker commands.

ACCEPTANCE (curl plus worker logs, recorded)
- Start a text run: it goes queued → ... → awaiting_strategy_review. Approve the stub strategy through POST /artifacts/{id}/approvals and it continues to awaiting_final_review. Approve the final artifact and the run is ready.
- Re-publishing the same outbox event twice produces one stage execution and one artifact.
- Kill the worker during a stage (docker compose restart worker): the sweep recovers the expired lease and the stage completes once.
- Cancel during a run: no stage publishes afterwards.
- Set the model-call budget to 0 via env: the stage fails with BUDGET_EXCEEDED and is retryable after the budget is raised.
- lint.sh is green, and compose has the new modules in the worker, scheduler and render-worker.

OUT OF SCOPE
Real stage logic. Each stage belongs to its own work package.

JOURNAL: journal/razvan/<date>-w2-1-t03-workflow-engine.md
````

#### W2-2: Private assets and media infrastructure · sebi · T04 (Alex supplies probing and codec constraints)
**Depends on:** W1-1 (`asset_rights`), W0-1b (ffprobe, MinIO). **Parallel with:** the rest of W2. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: sebi
TASK: W2-2 in docs/plans/remaining-work-agent-plan.md: finish T04. Add MIME allowlists with sniffing, probing, limits, rights attestation, authenticated streaming downloads, asset list and delete, and orphan cleanup. Backend first, then the small UI parts.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/sebi/sebi-tasks.md.
2. Read §3 of the plan (D-07, D-10, D-11) and §7.
3. Read technical-spec.md L107, L120, L151-155, L221 and L330-336, and the T04 row.
4. Read journals razvan/2026-12-12-asset-model.md, alex/2026-12-12-t04-s3-storage.md, alex/2026-12-12-t32-generate-video.md (probe_media) and sebi/2026-12-12-shorts-crud.md.

CURRENT STATE (audit at 91827ce)
- assets/service.py:41-127 streams uploads with a 100 MB cap and a sha256 checksum into a 0600 staging file. The worker (tasks/assets.py) uploads to S3. Presigned URLs are issued only when the asset is READY (service.py:129-142).
- The MIME type comes from the client header, with no allowlist and no sniffing, and is stored on the S3 object.
- duration, width and height (assets/models.py:32-34) are never set, and corrupt files are accepted.
- There is no asset_rights handling, no /content route, and no list or delete.
- Brand file removal only drops ids, so the files are orphaned (brand/service.py:188-199). A failed brand create leaves uploaded assets behind (brand/service.py:55-77).
- The shorts worker does not check the organization's deletion state.

BUILD
1. A per-kind allowlist with content sniffing (magic bytes; ffprobe for audio and video):
   - logo: png, jpeg, svg (sanitized, or rejected if unsafe), webp.
   - font: ttf, otf, woff, woff2.
   - brand guide: pdf.
   - video: mp4, mov, webm.
   - audio: mp3, wav, m4a.
   A mismatch returns UNSUPPORTED_MEDIA with the detected type. Store the sniffed MIME and use it as the S3 Content-Type.
2. Worker probe through app/infrastructure/generate_video/probe.py: fill duration_ms, width and height. Enforce D-11 for campaign source videos (60 s and 100 MB). Mark corrupt files failed with an actionable error.
3. Rights (D-10, human session only):
   - POST/GET /assets/{id}/rights (asset_rights table).
   - Export a require_rights(org_id, asset_ids) helper.
   - Call it from run creation (W1-1's POST /campaigns/{id}/runs) for source videos, raising RIGHTS_REQUIRED. This is a small, documented edit in Razvan's run service, allowed as an unblocking change.
4. GET /assets/{id}/content: authenticated streaming with HTTP Range support, Content-Type from the sniffed MIME, Content-Disposition attachment for non-media, and organization and deletion-state checks.
5. Presigned URL TTL of 300 s or less (D-07).
6. GET /assets (paginated, filter by kind) and DELETE /assets/{id}. Delete returns 409 ASSET_IN_USE when a brand, campaign input, short or run artifact references the asset; otherwise it deletes the storage object and the row.
7. Brand: deleting or replacing files removes the unreferenced assets. Brand create either reserves the brand row first or cleans up its uploaded assets on failure.
8. tasks/shorts.py and tasks/assets.py re-check the organization's deletion state before and after side effects. If the organization was deleted meanwhile, delete the uploaded object.
9. UI:
   - Brand and settings logo and font previews via /assets/{id}/content.
   - A rights attestation checkbox and text on campaign source video upload and brand asset upload, calling /rights.
   - Show UNSUPPORTED_MEDIA and limit errors inline.
   - Regenerate the client.

ACCEPTANCE (curl plus Playwright, recorded)
- A .png renamed to .mp4 is rejected with UNSUPPORTED_MEDIA.
- A 61 s video is rejected.
- A real mp4 gets duration_ms, width and height.
- GET /content with a Range header returns 206.
- Another organization's asset returns 404 for /content, /url and /rights.
- Deleting an asset used by a brand returns 409.
- Removing a logo in settings deletes the stored object once it is unreferenced.
- A run on a video without rights fails with RIGHTS_REQUIRED.
- lint.sh, frontend lint and tsc are green.

OUT OF SCOPE
Organization-wide purge (W6-1). Rendering (W2-7).

JOURNAL: journal/sebi/<date>-w2-2-t04-assets.md
````

#### W2-3: Evidence and provider interfaces: safe fetch, web search, cache · razvan · T05
**Depends on:** W1-1 (ErrorCode). **Parallel with:** the rest of W2. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: razvan
TASK: W2-3 in docs/plans/remaining-work-agent-plan.md: finish T05. Add a safe generic fetcher, a SearchProvider with a Brave adapter, a response cache, error mapping and evidence-id validation.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 of the plan (D-14, D-15, D-17) and §7.
3. Read technical-spec.md L38-51, L143-149, L279-284 (security) and the T05 row.
4. Read journals razvan/2026-12-12-research-fetch-layer.md, razvan/2026-12-12-t05-embedding-adapter.md, alex/2026-12-12-t05-audio-to-text.md and alex/2026-12-12-t05-text-to-audio.md.

BUILD
1. app/infrastructure/research/fetch.py, a safe fetcher:
   - http and https only.
   - Resolve DNS and block private, loopback, link-local, CGNAT, multicast and metadata addresses, IPv4 and IPv6 (including 169.254.169.254 and fd00::/8).
   - Revalidate every redirect, up to 3.
   - Stream with a size cap (2 MB, configurable) and a 15 s timeout.
   - Allowlist text/html, text/plain and application/pdf.
   - Respect robots.txt.
   - Extract the main text. If you add an extraction dependency, pin it and record it.
   - Store a raw_payload row with its content hash and attach it to a source_record.
2. app/infrastructure/research/search.py: a SearchProvider protocol (query, country, language, limit → results with url, title, snippet, publisher, published_at if known) and a BraveSearchProvider (BRAVE_SEARCH_API_KEY). Results become source_record rows with status "found". URLs come only from the provider (never a model).
3. Cache: keyed by (provider, normalized query, country, language), reused within the freshness windows of D-17. Deduplicate raw_payload by content hash.
4. Error mapping to ErrorCode:
   - PROVIDER_NOT_CONFIGURED: missing or placeholder key.
   - PROVIDER_FAILURE: provider 5xx or timeout after retries.
   - SOURCE_UNAVAILABLE: blocked, 4xx, robots or size limits. Record the source with status unavailable or failed.
5. A validate_evidence_ids(org_id, ids) helper that raises CROSS_ORGANIZATION_REFERENCE or NOT_FOUND for any unknown id. Stages must use it. Chat may keep silently dropping ids (chat/service.py:363-376), because chat is not a pipeline stage.
6. Budget: search and fetch accept an optional budget meter from StageContext (W2-1). Each query and page counts.
7. Routes (tags=["research"]), organization from CurrentOrganization:
   - POST /research/search (generic).
   - POST /research/fetch (by source ids).
   - GET /research/sources/{id}.
   Keep the existing Wikipedia routes.

ACCEPTANCE (curl, recorded)
- Fetching each of these is blocked with SOURCE_UNAVAILABLE and a clear reason, without any request leaving to a private address:
  - http://169.254.169.254/
  - http://localhost:8000/
  - http://127.0.0.1:5432/
  - a URL that redirects to a private IP
- Search without a key returns PROVIDER_NOT_CONFIGURED; with a key it returns source records.
- A second identical search within the freshness window is served from the cache.
- An oversized page aborts at the cap.
- lint.sh is green.

OUT OF SCOPE
Research planning, findings and the stage logic (W3-2).

JOURNAL: journal/razvan/<date>-w2-3-t05-providers.md
````

#### W2-4: Finish onboarding: atomic signup, a single organization, states and brand constraints UI · sebi · T06/T07
**Depends on:** W1-2. **Parallel with:** the rest of W2 (W2-5 adds the approve action). **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: sebi
TASK: W2-4 in docs/plans/remaining-work-agent-plan.md: finish T06 and T07 behavior. Add atomic signup with organization creation, the single-organization rule, onboarding states from the OQ-29 minimum, the campaign-creation gate, the product step, the brand constraints UI and unknown handling.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/sebi/sebi-tasks.md.
2. Read §3 of the plan (D-08, D-09, D-22) and §7.
3. Read technical-spec.md L105-106 and the T06 and T07 rows; product-spec.md M11 (L65-83) and OQ-28/29/30/32 (around L278-286).
4. Read journals sebi/2026-12-12-t06-*.md, sebi/2026-12-12-mandatory-onboarding-gate.md, sebi/2026-12-12-settings-editing.md and alex/2026-12-12-onboarding-and-product-ux-updates.md.
5. Read frontend/DESIGN.md and the Next.js docs.

BACKEND
1. POST /users/signup accepts organization_name (and optionally website). It creates the user and the organization in ONE transaction (users/service.py and organization/service.py). A failure leaves neither row.
2. D-08 single organization:
   - POST /organizations/ while an active organization exists returns 409 ORGANIZATION_EXISTS.
   - The setup "organization" step becomes PATCH of the existing organization.
   - CurrentOrganization resolves the user's single active organization. For legacy users with several, keep "newest" and log a warning.
3. D-09 onboarding:
   - Compute the minimum: name, industry, at least 1 ICP, brand voice, logo or no_logo, at least 1 product.
   - Write onboarding_state draft↔profile_submitted automatically when the minimum becomes met or unmet. Never set approved here; that is W2-5.
   - /onboarding/status returns state, is_complete and a "missing" list of field keys.
4. Campaign create and update require profile_submitted or approved, otherwise ONBOARDING_INCOMPLETE (campaign/service.py:37-60).
5. Unknowns: optional profile, ICP and product facts left empty are reported as "unknown" in API responses, as an explicit unknown marker in the schema. Never invent defaults.

FRONTEND
6. The signup form gets an organization name field, and the setup flow resumes from the "missing" list: Organization details → Profile → Brand → ICP → Product, the new step reusing components/products/product-form.tsx → Review.
   - Review is a read-only summary of everything entered, with "Unknown" for empty optional facts.
   - Leave a clearly marked slot for the "Approve profile" action that W3-9 wires to W2-5.
7. Brand form and settings (components/setup/brand-form.tsx, components/settings/brand-settings.tsx):
   - mandatory claims, disclaimers and prohibited messaging as tag inputs; guidelines text.
   - A "We have no logo" toggle, which hides the logo requirement.
   - Typed colors and fonts (D-22).
   - Asset warnings from the W2-2 errors.
8. RequireOnboarding uses the "missing" list for the redirect target. Regenerate the client.

ACCEPTANCE (curl plus Playwright, recorded)
- A new signup creates the user and organization together; a forced failure leaves neither.
- A second organization returns 409.
- A fresh account walks through all steps; reloading mid-way resumes at the first missing step.
- State becomes profile_submitted when the minimum is met, and returns to draft when the only ICP is deleted.
- Creating a campaign before the minimum returns ONBOARDING_INCOMPLETE, and the UI shows it.
- no_logo=true satisfies the logo requirement.
- lint.sh, frontend lint and tsc are green.

OUT OF SCOPE
Approve profile and versions (W2-5, with the UI in W3-9). Invitations (P1-2).

JOURNAL: journal/sebi/<date>-w2-4-t06-t07-onboarding.md
````

#### W2-5: Versions, approvals and the context assembler · razvan · T08
**Depends on:** W1-1, W1-2. **Parallel with:** the rest of W2. **Adds a migration:** no (the tables exist from W1-1).

````text
CONTRIBUTOR_NAME: razvan
TASK: W2-5 in docs/plans/remaining-work-agent-plan.md: T08. Add immutable profile and product versions, human approvals bound to hashes, and the context assembler that runs pin.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 of the plan (D-04, D-09, D-10, D-23) and §7.
3. Read technical-spec.md L82-86, L105-106 and L143-149 (merge order), and the T08 row; product-spec.md M11.4 and M11.6, and OQ-17 and OQ-30.
4. Read journals razvan/2026-12-12-t08-t09-organization-rag.md and the W1-1, W1-2 and W2-4 journals.

BUILD
1. app/modules/context/:
   - build_profile_snapshot(org) → canonical JSON with sorted keys covering organization, profile, markets, ICPs, brand (voice, colors, fonts, claims, disclaimers, prohibitions, no_logo, logo asset ids) and languages, plus a sha256.
   - build_product_snapshot(product) → JSON with price tiers and currency, plus a sha256.
2. Routes, with human-only approve actions (D-10):
   - POST /organizations/{id}/profile-versions creates or refreshes the single draft from current data.
   - GET /organizations/{id}/profile-versions lists versions.
   - POST /organizations/{id}/profile-versions/{vid}/approve takes a body content_hash that must match, otherwise STALE_VERSION. It writes the approval row, marks the version approved (immutable), and sets organization.onboarding_state=approved. It requires the minimum met (D-09).
   - The same three routes for products: /products/{id}/versions and approve.
   Editing data after approval leaves approved versions untouched, and the next draft shows a diff against the last approved one.
3. Context assembler: assemble_context(org, campaign_input_version) → snapshot.
   - Inputs: the approved profile version, the product version (approved, or snapshot-at-run-start, recorded per D-23), and the campaign refinements.
   - Applicable findings come through a hook interface that returns [] until W3-2 fills it.
   - Merge order: approved organization constraints > product facts > campaign refinements > findings (spec L149, OQ-30). The campaign audience may refine the ICP.
   - Conflicts list. A mandatory conflict blocks the run with a critical qa_issue. Examples: a campaign offer price contradicting an approved product price, or campaign text containing a prohibited message.
4. Wire it into run creation (W1-1's hook):
   - Require onboarding_state=approved, otherwise PROFILE_APPROVAL_REQUIRED.
   - Pin the approved profile version id, the product version id and the assembled snapshot on the run. Snapshots are immutable.
   - GET /runs/{id}/context returns it.
5. Expose organization_get_context(org, product_id, campaign_id) as a plain service function for MCP (W6-2).

ACCEPTANCE (curl, recorded)
- Approving with a stale hash returns STALE_VERSION. An agent token (W0-3) cannot call approve (401/403).
- Two campaigns created after one approval both pin the same profile version, without re-entering anything.
- Editing the brand after run 1: run 1's snapshot is unchanged, and run 2 (after re-approval) has the new data.
- A campaign whose offer price contradicts the approved product version is blocked with a visible conflict.
- A run before approval returns PROFILE_APPROVAL_REQUIRED.
- lint.sh is green, and the client is regenerated.

OUT OF SCOPE
UI (W3-9). Finding reuse (W3-2).

JOURNAL: journal/razvan/<date>-w2-5-t08-context-approvals.md
````

#### W2-6: Campaign intake UI and run page shell · sebi · T11 (UI) + T36 (shell)
**Depends on:** W1-2 (fields), W2-1 (cancel and retry endpoints; it can start against W1-1 routes). **Parallel with:** the rest of W2. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: sebi
TASK: W2-6 in docs/plans/remaining-work-agent-plan.md: T11 intake UI for the new fields, plus the T36 run page shell (start run, progress polling, failure, retry, cancel, artifact list).

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/sebi/sebi-tasks.md.
2. Read §3 of the plan (D-05, D-11, D-12, D-20) and §7.
3. Read technical-spec.md L95 (no fake percentages), L214-231 (routes and UI) and the T11 and T36 rows; product-spec.md §3 steps 1-2 and §5.
4. Read the W1-1, W1-2 and W2-1 journals and sebi/2026-12-12-campaign-persistence.md.
5. Read frontend/DESIGN.md and the Next.js docs.

BUILD
1. Campaign wizard (components/campaigns/campaign-details-form.tsx, campaign-source-form.tsx):
   - target country and target language, using the existing pickers in single mode;
   - platform, and placement filtered by platform (choice chips);
   - funnel stage, and objective including purchases and leads;
   - an offer sub-form with price, currency, discount, guarantee, shipping, availability and deadline, each with an "Unknown" option;
   - landing page URL, an optional metrics snapshot and audience notes;
   - selecting or uploading the source video, with rights attestation from W2-2.
   Show the input version history (version number and date) and the original vs normalized values once normalized is filled.
2. /dashboard/campaigns/[campaignId] becomes tabs: "Inputs" (the wizard in edit mode) and "Runs" (the list, plus a "Start run" button).
   - Start run calls POST /campaigns/{id}/runs with a fresh Idempotency-Key per click.
   - ONBOARDING_INCOMPLETE, PROFILE_APPROVAL_REQUIRED and RIGHTS_REQUIRED are shown as actionable messages linking to the fix.
3. New route /dashboard/campaigns/[campaignId]/runs/[runId]:
   - Poll GET /runs/{id} and /runs/{id}/stages every 3 s while the run is non-terminal or awaiting review.
   - The stage list shows status, elapsed time, attempt, warnings and the error message, with Retry on failed stages and Cancel on the run.
   - Never show a percentage or an ETA (spec L95).
   - An artifact list (kind, version, created) with a generic JSON viewer.
   - Placeholder tabs (Source, Research, Strategy, Results) with explicit "not available yet" states. Later work packages fill them.
4. Add Campaigns → Runs entry points where useful. Regenerate the client.

ACCEPTANCE (Playwright, recorded with screenshots)
- Create a campaign with all new fields, reload, and the values persist.
- Start a run: the stages progress (stubs from W2-1), the run reaches awaiting_strategy_review, and the UI shows it.
- Cancel works.
- A forced failure (for example the budget at 0) shows the error and a working Retry.
- Starting a run before profile approval shows the actionable message.
- Frontend lint and tsc are green.

OUT OF SCOPE
Artifact editors and approval buttons (W3-9). The results workspace (W5-1).

JOURNAL: journal/sebi/<date>-w2-6-t11-intake-run-shell.md
````

#### W2-7: Known-plan renderer and scene-plan compiler · alex · T32 (part 1) + T31 schema
**Depends on:** W0-1b (ffmpeg in the image). It can start right after W0-1b. **Parallel with:** everything. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: alex
TASK: W2-7 in docs/plans/remaining-work-agent-plan.md: the render feasibility path from spec §11 "hours 2-6". Define the ScenePlan schema and compiler, and extend the FFmpeg renderer so a hand-written plan renders a real, playable localized MP4 from an owned sample.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 of the plan (D-11, D-14, D-28) and §7.
3. Read technical-spec.md L300-340 (draft schema, scene plan JSON, compiler checks, media processing) and the T31 and T32 rows.
4. Read docs/plans/razvan/razvan-dubbed-video-prototype.md, and journals alex/2026-12-12-t32-generate-video.md and alex/2026-12-12-t05-text-to-audio.md.

CURRENT STATE
app/infrastructure/generate_video/renderer.py:27-225 muxes one video with one voiceover. It supports replace or mix, duration modes, list-argument subprocess, a temp directory, a timeout and output probing. It has no captions, overlays, cuts, end card or plan input. Only backend/scripts/generate_video_test.py calls it. ElevenLabs voice resolution adds Voice Library voices to the account (text_to_audio/providers/elevenlabs_voices.py:166).

BUILD
1. backend/app/modules/creative/scene_plan.py:
   - A ScenePlan Pydantic model with schema_version, matching spec §8.1 exactly.
   - Operations: keep, trim, reorder, overlay/caption, end card, replace_voiceover, mute_source_audio, and deterministic crop/mask only where specified.
   - Register the kind "scene_plan" in the artifact registry if W1-1 is merged; otherwise leave a TODO naming W1-1.
2. compile_scene_plan(plan, resolved_assets, placement_constraints, fonts) → RenderSpec, or raise errors listing every failure. The spec L328 checks are:
   - asset ownership (the caller resolves ids to org-owned local paths);
   - source bounds and durations;
   - output overlaps and gaps;
   - allowed operations;
   - safe-zone boxes;
   - font availability;
   - text measurement (Pillow ImageFont, using the brand font file or a bundled fallback);
   - glyph coverage: every character of every caption must exist in the chosen font. If the brand font lacks Cyrillic, fall back to a bundled open-licensed font with Cyrillic coverage and record a warning.
3. Extend the renderer:
   - trim and concat or reorder segments with filter_complex;
   - captions through a generated ASS subtitle file, so text is data and never shell input; Romanian diacritics, Bulgarian Cyrillic (D-13), quotes and colons must render;
   - a brand end card (color or image plus text, brand font);
   - voiceover segments placed on the output timeline (adelay/amix);
   - muting source speech (D-28);
   - output H.264/AAC MP4 keeping the source aspect ratio.
   Use a per-job temp dir, the existing timeout, and CPU, memory and file-size limits via resource.setrlimit in the subprocess preexec. Record the ffmpeg version in the output metadata.
4. TTS licensing (D-14): stop auto-adding Voice Library voices. Use only the premade voice ids configured in ELEVENLABS_VOICES per language, and fail with PROVIDER_NOT_CONFIGURED if none is configured.
5. Add an operator script, backend/scripts/render_known_plan.py (D-02): input an owned sample and a JSON plan; output an MP4 plus a JSON report (streams, duration, drift between audio and video ends).
6. Expose render_plan(org_id, plan, ...) → stored asset, for W4-5 to call from the render stage. Store the MP4 as an organization asset with a sha256.

ACCEPTANCE (recorded commands)
- A plan with trim, reorder, captions (with Romanian diacritics, Bulgarian Cyrillic and quotes), an end card and a TTS voiceover renders.
- `ffmpeg -v error -i out.mp4 -f null -` exits 0.
- ffprobe shows H.264 and AAC; the A/V end drift is under 100 ms.
- A plan with an overlap, an out-of-bounds trim or a missing font fails compilation with a precise message.
- No Voice Library voice is added.
- lint.sh is green.
- If P-2 or P-5 are missing, use a self-made test clip and a silent or fixture audio track, and record that the live TTS or owned-sample check is pending.

OUT OF SCOPE
LLM scene planning (W4-4). The render stage and queue integration (W4-5). Final QA (W4-6).

JOURNAL: journal/alex/<date>-w2-7-t32-known-plan-render.md
````

### Wave 3: Source analysis, research and strategy

Common facts for the Wave 3 backend prompts:
- Each stage lives in its own module and registers a real handler in place of its W2-1 stub.
- Each stage writes typed artifacts through the W1-1 registry.
- Each stage uses `ai/messages` with a `response_model`, plus deterministic validation after the call.
- Each stage counts its model calls and searches against the run budget.

#### W3-1: Source persuasion and audience analysis · alex · T13
**Depends on:** W2-1, W2-5 (context snapshot). **Parallel with:** W3-6. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: alex
TASK: W3-1 in docs/plans/remaining-work-agent-plan.md: T13, the "source_analysis" stage. It extracts offer, persuasion, objective, invariants and source audience from the campaign input, labels every field by origin, and links each strategic inference to a copy span or scene.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 of the plan (D-04, D-05, D-14) and §7.
3. Read technical-spec.md L38-51, L122-141 (claim shape) and L285-294 (source persuasion row), and the T13 row; product-spec.md M1.3, M2.1 and M8.1.
4. Read the W1-1, W2-1 and W2-5 journals, and the chat module (modules/chat/service.py), which is the reference for schema-validated LLM calls.

BUILD
1. Create backend/app/modules/source_analysis/ with schemas.py, service.py and stage.py.
2. The SourceAnalysis artifact (kind source_analysis, schema_version 1). Every field is a Claim:
   - hook; pain points; desires;
   - offer framing; objective; funnel stage;
   - persuasion techniques; tone;
   - invariants: the brand and product claims that must survive;
   - source audience: who, motivations and context; demographics stay unknown unless supplied;
   - cultural references, a list with the exact text span or scene id and time.
   origin is supplied (copied from inputs or the context snapshot), extracted (verbatim in the input) or inferred (model). Inferred fields carry a confidence_reason.
3. Inputs are the campaign input version, the run's context snapshot and, for video runs, the latest source_transcript and source_scenes artifacts (W3-6). If those are missing on a video run, fail with an actionable error instead of guessing.
4. Deterministic post-validation:
   - Every extracted span exists verbatim in the input.
   - Every scene id and time exists.
   - Supplied fields equal their input values.
   - No URLs appear anywhere in the model output.
   On failure, make one corrective re-ask within budget, then fail the stage.
5. Store normalized ad fields back as the artifact's normalized block. Sebi's UI shows original vs normalized (T11).
6. The user edits through POST /artifacts/{id}/versions (W1-1). Later stages always read the latest version.

ACCEPTANCE
- A text campaign run produces a source_analysis artifact in which every field has an origin and inferred fields have reasons.
- An edit creates version 2, and the next stage reads version 2.
- Model output containing a fabricated span or a URL is rejected (simulate with a stubbed provider response through the existing provider factory test hook, or document how you forced it).
- Budget usage increments.
- lint.sh is green.
- If P-1 is missing, record which checks are unverified live.

OUT OF SCOPE
Video transcript and scenes (W3-6). UI (W3-9).

JOURNAL: journal/alex/<date>-w3-1-t13-source-analysis.md
````

#### W3-2: Bounded research, findings and reuse · razvan · T17 + T09
**Depends on:** W2-3, W2-1, W2-5, W3-1. **Parallel with:** W3-3. **Adds a migration:** no (finding tables from W1-1).

````text
CONTRIBUTOR_NAME: razvan
TASK: W3-2 in docs/plans/remaining-work-agent-plan.md: T17 (research plan, search, fetch and extraction) and T09 (finding storage, reuse and freshness). The "research" stage, plus the findings APIs.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 of the plan (D-13, D-14, D-15, D-17) and §7.
3. Read technical-spec.md L111, L122-149 and L279-294, and the T09 and T17 rows; product-spec.md M3.1, M3.2, M3.7 and M11.5.
4. Read journals razvan/2026-12-12-research-fetch-layer.md and the W2-3 and W3-1 journals.

BUILD
1. research_plan:
   - Deterministic section templates: interests/cultural, competitors, consumer psychology, offer norms, creative conventions and platform rules.
   - Each template is applied to the target country/language, the product category, and the source_analysis cultural references and audience.
   - The model may add at most a few extra queries within the total budget (20 queries, 40 pages).
   - Store a research_plan artifact.
2. Reuse first (T09): research_lookup(org, country, category, product, audience).
   - It returns applicable, non-stale findings: org-private plus global, filtered on tenant, country, category, product, audience and freshness.
   - It flags stale ones (valid_until in the past) for revalidation: re-fetch the source; if the content changed, create a superseding finding.
   - It excludes inapplicable findings with a logged reason.
   - It skips queries already answered by fresh findings.
3. Search and fetch go through W2-3 (Brave plus Wikipedia, run concurrently, within budget), and every result is stored as a source_record.
4. Extraction:
   - The model proposes candidate findings in the Claim shape, citing source_record ids. Alex supplies the model-based extraction helper per the handoff; you own validation.
   - Validate with validate_evidence_ids, and reject URLs not present in the source records.
   - Store each finding with review_status=draft, a freshness class and valid_until (D-17), plus a finding_evidence row with an excerpt.
   - Hypotheses are never marked reviewed or verified by code.
5. Completeness: every section ends with findings OR an explicit unavailable record giving the reason (no key, blocked, budget, no results). Store a research_summary artifact.
6. Fill W2-5's findings hook, so assemble_context includes applicable findings.
7. Routes (tags=["research"]):
   - GET /research/findings (filters: section, country, category, stale, review_status; paginated).
   - GET /research/findings/{id}.
   - POST /research/findings/{id}/review, human only: reviewed or rejected, with a note.

ACCEPTANCE (recorded)
- With P-4 and P-1 present, a run produces real source records with retrieved_at, findings with evidence excerpts, and every section either filled or explicitly unavailable.
- A second campaign with the same country and category reuses findings: the logs show lookup hits and fewer searches.
- A finding whose valid_until you set into the past on your own test data appears as stale and is revalidated.
- An invented source id in model output is rejected.
- Exhausting the budget gives partial findings plus a reviewable warning.
- Without keys: Wikipedia-only plus explicit unavailable sections.
- lint.sh is green.

OUT OF SCOPE
Interest mapping (W3-3). Competitor and offer artifacts (W3-5, W3-7). UI (W3-9).

JOURNAL: journal/razvan/<date>-w3-2-t17-t09-research.md
````

#### W3-3: Interest and reference mapping · razvan · T18 (completion)
**Depends on:** W3-1 (W3-2 for evidence ids, when available). **Parallel with:** W3-2. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: razvan
TASK: W3-3 in docs/plans/remaining-work-agent-plan.md: finish T18 as the "interest_mapping" stage. Extract interests and references from the source analysis, look up aliases first, match them, persist gap records, and require at least 3 mappings or unresolved entries.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 of the plan (D-13, D-18) and §7.
3. Read technical-spec.md L233-277 and the T18 row.
4. Read journals razvan/2026-12-12-interest-taxonomy-models.md, razvan/2026-12-12-interest-role-embeddings.md, razvan/2026-12-12-interest-matching-engine.md and the W0-4 journal.

BUILD
1. Inputs: the source_analysis cultural references and interests, plus campaign text.
   - Alias-first lookup in interest_term, by language and country.
   - An unmatched reference gets a model proposal of a canonical name only (no URLs, no QIDs invented) and becomes an unresolved candidate.
2. Call the existing match_interests for the target country, with roles ordered and draft roles labeled provisional (D-18). Keep score_mode=qualitative, scoring_version equivalence-v1 and the calibrated threshold, with the threshold recorded in the artifact.
3. The interest_mapping artifact holds mappings plus gap records. Each record has from, to (or null), components (role score; audience and seasonality null with unknown_reason), basis, evidence_ids (finding ids from W3-2 when relevant), unknown_reason and provisional.
4. If role embeddings are missing because P-1 is missing, fail with PROVIDER_NOT_CONFIGURED and an actionable message, not a silent empty mapping.
5. Add GET /interests/mappings/{artifact_id}, or rely on GET /artifacts/{id}; choose and record.
6. Demo coverage (D-13): extend app/alembic/seeders/seed_interests.py with BG terms (bg) and BG role versions for the demo's references: a hip-hop/trap festival, a seaside vacation, Costinești, and early-bird/presale ticket culture. Mark the new roles draft (provisional) until the BG reviewer (P-6) reviews them. Never invent Wikidata QIDs.

ACCEPTANCE
- On the demo fixture (D-13, RO→BG), the stage yields at least 3 mappings or unresolved entries, each with basis and provisional flags.
- With zero seeded matches, the output contains explicit unresolved records, not an empty list.
- lint.sh is green.
- Record whether embeddings were refreshed live (P-1).

OUT OF SCOPE
The T29 historical scoring pipeline (P1-6).

JOURNAL: journal/razvan/<date>-w3-3-t18-interest-mapping.md
````

#### W3-4: Target audience segments · alex · T19
**Depends on:** W3-2, W3-3. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: alex
TASK: W3-4 in docs/plans/remaining-work-agent-plan.md: T19, the "audience" stage. Produce 1-3 motivation-based target segments, with correspondence and differences against the source audience, cited claims and unknown demographics. One segment is recommended and justified.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 and §7 of the plan.
3. Read technical-spec.md L271-277 and the T19 row; product-spec.md M2.2 and M2.3 and the quality criteria (L234).
4. Read the W3-1, W3-2 and W3-3 journals.

BUILD
1. Create backend/app/modules/audience/ with schemas.py, service.py and stage.py.
2. The audience_segments artifact holds 1-3 segments. Each segment has:
   - a name, motivations, context and needs;
   - correspondence with and differences from the source audience;
   - claims (Claim shape) citing finding ids, with confidence;
   - demographics, which stay null with unknown_reason unless a finding supports them, and never with unsupported precision;
   - a recommended flag (exactly one segment) with a justification.
3. Deterministic validation:
   - Every cited finding exists through validate_evidence_ids.
   - There are 1-3 segments and exactly one is recommended.
   - No population or reach numbers appear unless taken verbatim from a finding.

ACCEPTANCE
- A demo run yields a valid artifact with one justified recommended segment.
- Unsupported demographic precision is rejected.
- lint.sh is green.

JOURNAL: journal/alex/<date>-w3-4-t19-segments.md
````

#### W3-5: Competitor and paid-creative comparison, and creative conventions · razvan · T20 + T22
**Depends on:** W3-2. **Parallel with:** W3-4 and W3-6. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: razvan
TASK: W3-5 in docs/plans/remaining-work-agent-plan.md: T20 ("competitors" stage → competitor_comparison) and T22 ("creative_conventions" stage → creative_conventions).

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 of the plan (D-15) and §7.
3. Read technical-spec.md L285-294 and the T20 and T22 rows; product-spec.md M8.2, M8.5 and M10.3, and the quality criteria.
4. Read the W3-2 journal.

BUILD
1. competitor_comparison, built from research findings and extra bounded searches through W2-3. It holds local competitors and paid or organic creative examples. Each example carries:
   - advertiser, platform, URL (from source records only) and retrieved_at;
   - a paid/organic classification with its basis, or "unknown";
   - the message, offer and format observed.
   Require at least 2 relevant examples; otherwise output an explicit insufficient_evidence result with the reasons. Never infer performance: reject any performance or reach number not quoted from a source.
2. creative_conventions: at least 3 evidence-linked instructions (hook style, format, tone, text density, local references), each citing findings. Otherwise output an explicit missing-evidence result.
3. Validate deterministically: evidence ids exist, URLs exist in source records, and there are no performance claims.

ACCEPTANCE
- A demo run yields both artifacts, either filled or explicitly insufficient.
- Fabricated URLs or metrics are rejected.
- lint.sh is green.

JOURNAL: journal/razvan/<date>-w3-5-t20-t22.md
````

#### W3-6: Video source analysis: probe, timecoded transcript, scenes, frames and text boxes · alex · T12
**Depends on:** W2-1, W2-2 (probe, rights), W0-1b (ffmpeg). **Parallel with:** W3-1 through W3-5. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: alex
TASK: W3-6 in docs/plans/remaining-work-agent-plan.md: T12, the "source_media" stage for video runs. It produces timecoded transcript, scene, frame, on-screen text box and cultural-reference note artifacts, all editable through new versions.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 of the plan (D-11, D-14, D-25) and §7.
3. Read technical-spec.md L330-336 and the T12 row; product-spec.md M1.4, M1.5 and V1.
4. Read journals alex/2026-12-12-t05-audio-to-text.md, sebi/2026-12-12-short-transcript.md and the W2-2 and W2-7 journals.

CURRENT STATE
tasks/shorts.py:28-71 sends the whole video to ElevenLabs STT and keeps only result.text. Timestamps are off, the upload is never probed, and failures are not stored.

BUILD
1. Create backend/app/modules/source_analysis/media_stage.py, registered as "source_media" with applies_to=video.
2. Probe and validate against D-11. Extract audio with ffmpeg (mono, 16 kHz).
3. Run STT with timestamps on, keeping segments and words in integer ms, the provider, the model and its version, and confidence where available. Pass a BCP-47 language derived from glottocode (D-25). Store a source_transcript artifact.
4. Scene detection with the ffmpeg scene filter and showinfo timestamps: boundaries in ms. Extract representative frames (first, middle and last per scene) and store them as organization assets. Store a source_scenes artifact.
5. On-screen text boxes and cultural-reference notes come from the configured multimodal model through ai/messages. If image input is unsupported there, extend the adapter minimally, or mark the text boxes unknown with a reason (record which). Each item has a time range and confidence.
6. Corrected transcripts and scene notes are saved through POST /artifacts/{id}/versions; the original version is kept.
7. Keep Short.transcript working as it is. Optionally refactor shorts.transcribe to reuse the same timecoded extraction.

ACCEPTANCE
- On the owned sample (P-5), or a self-made clip if it is missing, the stage yields a timecoded transcript, scenes with ms boundaries, stored frames, and text boxes or explicit unknowns.
- Editing the transcript creates version 2 and version 1 stays.
- A corrupt or oversized video fails with an actionable error.
- lint.sh is green.
- Record the live STT status (P-2).

OUT OF SCOPE
The persuasion analysis (W3-1, which consumes these artifacts). UI editors (W3-9).

JOURNAL: journal/alex/<date>-w3-6-t12-video-analysis.md
````

#### W3-7: Psychology and offer assessment, targeting suggestions, placement rules · razvan · T21 + T23 (+ D-16 seed)
**Depends on:** W3-2, W3-3, W3-4 (segments for targeting). **Adds a migration:** no (the table exists from W1-1).

````text
CONTRIBUTOR_NAME: razvan
TASK: W3-7 in docs/plans/remaining-work-agent-plan.md: T21 ("offer_psychology" stage → psychology_findings + offer_assessment), T23 ("targeting" stage → targeting_suggestions), and the placement_rule_version seed (D-16).

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 of the plan (D-12, D-15, D-16) and §7.
3. Read technical-spec.md L114 and L285-298, and the T21 and T23 rows; product-spec.md M8.3, M8.4 and M10.2, and OQ-17.
4. Read the W2-5, W3-2, W3-3 and W3-4 journals.

BUILD
1. psychology_findings: motivation and objection mappings for the recommended segment, each citing findings.
2. offer_assessment: a table of offer elements (price, discount, guarantee, shipping, availability, deadline). Each row has: the source value, the local norm (from findings, or unknown), a recommendation (keep, adapt or needs_approval), the rationale and the evidence.
   - Deterministic rule: any offer value not present in the campaign input, the product version or the approved context is a fabrication.
   - Such a value is forced to needs_approval, flagged, and never applied downstream (OQ-17).
3. targeting_suggestions:
   - Always include a broad option.
   - Interest and behavior options come from interest_mapping and segments.
   - Verification status is "unverified" by default.
   - Each option links to its rule evidence (placement_rule_version and findings).
   - Restricted attributes are flagged from a static list in code (under-18, health, politics, religion, sexuality, financial hardship).
   - Suggestions are kept separate from insights.
4. Seed placement_rule_version (an idempotent seeder registered in the W0-1b startup entrypoint) for instagram_reels, instagram_stories and tiktok_in_feed: aspect ratio, safe zones, maximum duration, text/caption limits, source_url to the official help page, and checked_at. verification_status=unverified unless a human verified it. Add GET /placement-rules (tags=["placement-rules"]).

ACCEPTANCE
- Demo-run artifacts are valid.
- A fabricated discount in model output ends up as needs_approval and is flagged.
- Targeting always includes a broad option and flags restricted attributes.
- The rules for the 3 placements are seeded, with URLs and dates.
- lint.sh is green.

JOURNAL: journal/razvan/<date>-w3-7-t21-t23-placement-rules.md
````

#### W3-8: Strategy, paid brief and the strategy approval gate · alex · T24
**Depends on:** W3-1 through W3-7. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: alex
TASK: W3-8 in docs/plans/remaining-work-agent-plan.md: T24, the "strategy" stage. Combine all upstream artifacts into the local strategy and the conversion-oriented paid brief, with material-change rationale and conflicts. Gate drafting on a human approval bound to the strategy hash.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 of the plan (D-04, D-10) and §7.
3. Read technical-spec.md L82-86 and L285-294, and the T24 row; product-spec.md M3.4, M8.6 and M10.4.
4. Read all W3 journals and the W2-1 journal (gates).

BUILD
1. The strategy artifact covers:
   - positioning; the target segment (from audience_segments);
   - key message; proof points; the offer decision (from offer_assessment; needs_approval items stay unresolved);
   - creative direction (from creative_conventions); the platform and placement plan, plus targeting (from targeting_suggestions);
   - the conversion objective; risks and unknowns;
   - material changes versus the source, each with a rationale and evidence; and conflicts.
   Every recommendation references artifact ids and/or finding ids, and every missing section is an explicit unknown.
2. Deterministic validation:
   - References exist.
   - Approved brand constraints are not contradicted: mandatory claims are present and prohibited messaging is absent.
   - Fabricated offers are not applied.
3. Replace the W2-1 strategy stub. Configure the copy stage with requires_approval_of=strategy, so the run enters awaiting_strategy_review and drafting refuses with STRATEGY_APPROVAL_REQUIRED until a human approves the exact content_hash.
4. A user edit of the strategy (a new version) changes the hash, so the approval is void. Downstream drafts, evaluations and renders made from older versions are marked superseded (spec L84).

ACCEPTANCE
- A demo run stops at awaiting_strategy_review with a complete strategy.
- Calling the copy stage early fails with STRATEGY_APPROVAL_REQUIRED.
- Approving continues the run.
- Editing after approval requires re-approval.
- lint.sh is green.

JOURNAL: journal/alex/<date>-w3-8-t24-strategy-gate.md
````

#### W3-9: UI for profile approval, source editors, research, segments and strategy approval · sebi · contributions to T08/T12/T13/T19/T24 (+ T36 tabs)
**Depends on:** each backend work package it shows (W2-5, W3-1, W3-2, W3-3, W3-4, W3-6, W3-8). Build each tab as soon as its backend lands. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: sebi
TASK: W3-9 in docs/plans/remaining-work-agent-plan.md: the UI contributions owed under sebi-tasks.md "Dependencies and handoffs":
- profile approval and version history (T08);
- transcript, scene and source-assumption editors (T12, T13);
- research and evidence views (T09, T17);
- interest mapping and segment display (T18, T19);
- strategy review and approval (T24).

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/sebi/sebi-tasks.md.
2. Read §3 of the plan (D-09, D-10) and §7.
3. Read technical-spec.md L122-141 and L214-231; product-spec.md §3 steps 3-6 and §5.
4. Read the journals of W2-5, W3-1, W3-2, W3-3, W3-4, W3-6 and W3-8.
5. Read frontend/DESIGN.md and the Next.js docs.

BUILD
1. Profile approval:
   - The onboarding Review step and Settings get a "Profile versions" panel: draft vs last approved diff, version history, and "Approve profile" (POST .../approve with content_hash).
   - Show STALE_VERSION as "data changed, review again".
   - The same for product versions on the product edit page.
2. Run page tabs (from W2-6):
   - Source:
     - source_analysis fields, each with an origin badge (supplied, extracted, inferred, verified) and an evidence pointer: highlight the text span, or seek to the scene time on video runs. Show the confidence reason.
     - An Edit action that saves through POST /artifacts/{id}/versions.
     - For video runs, a transcript editor (word/segment timing) and scene notes, both saving new versions.
   - Research: findings grouped by section, with source title and link, publisher, retrieved_at, freshness/stale badge and review status; unavailable sections shown explicitly; a "Mark reviewed/rejected" action through POST /research/findings/{id}/review.
   - Interests: a mapping table with from, to, basis, provisional and unresolved.
   - Audience: segments, the recommended segment and its justification, citations, and demographics shown as "Unknown".
   - Strategy: every section with its references, conflicts and material changes. A banner when the run is awaiting_strategy_review. "Approve strategy", bound to the artifact hash. Edit through a new version, with a re-approval notice.
3. A reusable Evidence drawer component that opens from any finding, citation or source link.
4. Never offer a control that bypasses a gate. Show backend error codes as actionable text.

ACCEPTANCE (Playwright, screenshots, recorded)
- Approve the profile, then start a run.
- Edit a source field: version 2 appears.
- Open the evidence drawer from a strategy recommendation.
- Approve the strategy: the run continues.
- Editing after approval shows the re-approval need.
- Frontend lint and tsc are green.

JOURNAL: journal/sebi/<date>-w3-9-artifact-editors-approvals.md
````

### Wave 4: Creative and evaluation

The text track (W4-1 → W4-2 → W4-3) completes the **text-only path**. The video track (W4-4 → W4-5 → W4-6) completes the **video path**. One agent can work each track in parallel, because the two touch disjoint modules (`creative/copy*`, `evaluation/*` vs `creative/scene_plan*`, `creative/render*`). Coordinate edits to `evaluation/` when W4-2 starts covering scene plans.

#### W4-1: Localized copy · alex · T30
**Depends on:** W3-8. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: alex
TASK: W4-1 in docs/plans/remaining-work-agent-plan.md: T30, the "copy" stage. Produce target-language headline, body and CTA, plus placement-specific elements. Each element carries a rationale, approved claim references, the mandatory disclaimers, and passes the hard checks.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 and §7 of the plan.
3. Read technical-spec.md L300-306 (draft/copy schema), L346 (hard checks) and the T30 row; product-spec.md M4.1 and M10.4.
4. Read the W3-8 and W3-7 journals (placement rules).

BUILD
1. The copy artifact holds per-placement elements: primary text, headline, CTA, on-screen hook and caption. Each element has its target-language text, a rationale citing strategy sections, the approved claim ids used, and the disclaimers included.
2. Hard checks in code. A failure is a critical qa_issue, and the stage makes one corrective re-ask within budget:
   - the required fields are present;
   - the mandatory brand claims and disclaimers appear as exact strings;
   - prohibited messaging patterns are absent;
   - every claim references an approved claim or a supported finding;
   - length limits match placement_rule_version.
3. Run the stage only after strategy approval (the gate from W3-8). The text path ends here for content.

ACCEPTANCE
- A text campaign produces usable copy for the selected placement.
- Removing a mandatory disclaimer from the model output is caught by the hard check.
- An over-length headline is flagged.
- lint.sh is green.

JOURNAL: journal/alex/<date>-w4-1-t30-copy.md
````

#### W4-2: Seven-dimension rubric, paid checks and one bounded revision · alex · T33 + T34
**Depends on:** W4-1. W4-4 is needed before the video dimensions apply. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: alex
TASK: W4-2 in docs/plans/remaining-work-agent-plan.md: T33, the "evaluation" stage (7-dimension 0-2 rubric, hard checks, paid, landing-page and policy checks), and T34, the "revision" stage (at most one revision, then re-evaluation, keeping both drafts).

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 (D-17) and §7 of the plan.
3. Read technical-spec.md L342-348, L86 and L294-298, and the T33 and T34 rows; product-spec.md M9.1, M9.2, M10.6 and the quality criteria.
4. Read the W4-1 and W3-7 journals.

BUILD
1. The evaluation artifact has seven dimensions scored 0, 1 or 2: objective alignment, audience relevance, cultural fit, persuasive clarity, differentiation, brand fidelity and evidence support.
   - Each score carries a reason, references and a fix.
   - Unknown evidence cannot meet the evidence criterion.
   - Scores are heuristic. Never output CTR, ROAS or lift predictions; reject them if the model produces them.
2. Paid checks:
   - hook (first 1-3 s or the first line), offer credibility;
   - landing-page consistency: fetch through the W2-3 safe fetcher when a URL was supplied, else "unknown", which never counts as a pass;
   - placement and policy checks against placement_rule_version, citing the rule source; an unverified rule gives an "unverified" status.
3. Write a qa_issue for each problem, with severity, rule, location and fix.
4. Revision:
   - If actionable issues exist, revise once (copy, and the scene plan on video runs) and re-evaluate.
   - Keep the original and revised drafts, both evaluations, and the dispositions.
   - Increment run.revision_count.
   - A second revision request gives REVISION_LIMIT_REACHED.
   - A revision that materially changes the offer, objective or strategy sends the run back to awaiting_strategy_review (spec L86).
5. Remaining subjective weaknesses stay as visible warnings. Critical defects keep blocking (W4-3).

ACCEPTANCE
- A demo text run shows the rubric, the issues, one revision, and before/after artifacts.
- Forcing a second revision fails.
- A material offer change returns the run to strategy review.
- An unknown landing page is reported as unknown, not as passed.
- lint.sh is green.

JOURNAL: journal/alex/<date>-w4-2-t33-t34-evaluation-revision.md
````

#### W4-3: Final copy QA and readiness, completing the text path · alex · T35 (part a)
**Depends on:** W4-2. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: alex
TASK: W4-3 in docs/plans/remaining-work-agent-plan.md: the copy half of T35, the "qa" stage on text runs. Final copy QA plus the readiness rule, then the run moves to awaiting_final_review. A human final approval makes it ready. This completes the text-only P0 path.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 (D-10) and §7 of the plan.
3. Read technical-spec.md L346-350 and the T35 row; product-spec.md M5.5, M9.3 and §5.
4. Read the W4-2 and W2-1 journals.

BUILD
1. Final copy QA:
   - language identification (assisted, with uncertainty);
   - claim support (claims link to approved claims or supported findings);
   - mandatory strings and prohibited patterns;
   - layout overflow and length limits per placement;
   - brand constraints;
   - cultural-risk notes (assisted).
   Store a qa_report artifact and qa_issue rows.
2. Readiness rule (spec L348). The run is ready only when:
   - no critical issue is unresolved;
   - the required approvals and rights are present;
   - all required artifacts are complete;
   - the selected placement's mandatory checks pass;
   - commercial claims are resolved.
   Otherwise the run is blocked, with the blockers listed.
3. Replace the qa stub: a passing run goes to awaiting_final_review, and the final approval (human, hash-bound, on the qa_report) moves it to ready.

ACCEPTANCE (end to end, recorded)
- A text-only campaign goes from submit → source assumptions → research → strategy approval → copy → rubric and revision → QA → final approval → ready.
- An injected critical issue (for example a missing disclaimer) blocks ready, and the blocker is visible through the API.
- lint.sh is green.

JOURNAL: journal/alex/<date>-w4-3-t35a-copy-qa-text-path.md
````

#### W4-4: Scene plan from strategy and copy · alex · T31
**Depends on:** W2-7, W3-6, W3-8, W4-1. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: alex
TASK: W4-4 in docs/plans/remaining-work-agent-plan.md: T31, the "scene_plan" stage on video runs. A model-produced ScenePlan, validated by the W2-7 compiler, with keep/change/replace intents, audio decisions, localized text, evidence, and at least one non-translation change.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 (D-28) and §7 of the plan.
3. Read technical-spec.md L306-340 and the T31 row; product-spec.md M4.2, V2 and V4.
4. Read the W2-7, W3-6, W3-8 and W4-1 journals.

BUILD
1. Inputs: the approved strategy, copy, source_transcript, source_scenes and placement rules.
2. The model output is validated as a ScenePlan. It holds:
   - per-scene time ranges and an intent (keep, trim, reorder or replace);
   - the audio decision: a voiceover script per segment in the target language, and mute or keep for source speech per D-28;
   - localized overlay and caption text;
   - an end card;
   - evidence references.
3. Require at least one approved non-translation change: a new hook, a reorder or a local end card.
4. Run compile_scene_plan (W2-7). Compiler errors go back as corrective feedback for one re-ask within budget, then fail with the errors listed.
5. Unsupported operations, such as footage replacement, are explicit errors and are never silently dropped.

ACCEPTANCE
- A video demo run yields a scene_plan that compiles and contains a non-translation change.
- An invalid plan (overlap or out-of-bounds) is corrected or fails with precise errors.
- lint.sh is green.

JOURNAL: journal/alex/<date>-w4-4-t31-scene-plan.md
````

#### W4-5: Render stage on the render queue · alex · T32 (part 2)
**Depends on:** W4-4, W2-1 (render queue), W2-2 (rights). **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: alex
TASK: W4-5 in docs/plans/remaining-work-agent-plan.md: finish T32 as the "render" stage. Licensed TTS per segment with measured timing, the rights gate, compile and render through W2-7, and the MP4 stored as a render_output artifact. It runs on the "render" queue (D-27). Text runs skip this stage.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 (D-14, D-27, D-28) and §7 of the plan.
3. Read technical-spec.md L330-340 and the T32 row; product-spec.md M4.3, M4.4, M10.5 and V3.
4. Read the W2-7 and W4-4 journals.

BUILD
1. Rights gate: the source video must have asset_rights (W2-2), and the voice must be a configured premade voice with its license note. Otherwise fail with RIGHTS_REQUIRED.
2. TTS per voiceover segment in the target language (ElevenLabs premade voice).
   - Measure each segment's duration.
   - When audio overruns its slot, make an explicit, recorded timing decision: shorten the script in one re-ask, extend the scene within bounds, or flag it.
   - Never silently cut.
3. Compile the plan, then render with render_plan (W2-7). Store the MP4 asset and a render_output artifact with the ffmpeg version, input hashes, duration and streams.
4. Register the stage on the render queue with concurrency 1. Failed renders produce a failed stage with an actionable error and no downloadable "success" asset.

ACCEPTANCE
- A video demo run renders a playable MP4 with target-language voiceover, captions, an end card and a non-translation edit.
- A run without rights fails with RIGHTS_REQUIRED.
- Two simultaneous renders execute one at a time.
- lint.sh is green.
- Record the live TTS status (P-2).

JOURNAL: journal/alex/<date>-w4-5-t32-render-stage.md
````

#### W4-6: Final media QA, completing the video path · alex · T35 (part b)
**Depends on:** W4-5, W4-3. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: alex
TASK: W4-6 in docs/plans/remaining-work-agent-plan.md: the media half of T35. Final video QA on video runs: complete decode, metadata, A/V drift, caption bounds, measured layout, and sampled frames around edits. Critical defects block ready. This completes the video P0 path.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 and §7 of the plan.
3. Read technical-spec.md L346-350 and the T35 row; product-spec.md V5 and M5.5.
4. Read the W4-3 and W4-5 journals.

BUILD
1. Media checks, in addition to the W4-3 copy QA:
   - `ffmpeg -v error -f null` full decode;
   - stream and duration metadata against the plan;
   - A/V endpoint drift of 100 ms or less;
   - subtitle intervals inside the duration;
   - measured text boxes inside the placement safe zones.
   Sample the first and last frames and the frames around every edit and overlay transition, and store them as assets for human review.
2. Write qa_issue severities. The readiness rule from W4-3 applies, and a failed render or critical defect blocks ready.
3. The final human review sees the preview (W5-1) and approves the qa_report hash. Only then is the run ready and the MP4 downloadable as a successful output.

ACCEPTANCE (end to end, recorded)
- A video campaign goes from owned source with speech and text → corrected timecodes → approved strategy → plan → real localized audio, overlays and a non-translation edit → decoded, playable MP4 → final approval → ready.
- A deliberately broken render, for example audio truncated by more than 100 ms, is blocked.
- lint.sh is green.

JOURNAL: journal/alex/<date>-w4-6-t35b-media-qa-video-path.md
````

### Wave 5: Review and export

#### W5-1: Results workspace and final review · sebi · T36
**Depends on:** W4-3 for text, W4-6 for video. The copy and rubric views can start after W4-2. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: sebi
TASK: W5-1 in docs/plans/remaining-work-agent-plan.md: T36, the results workspace. Side-by-side original vs adapted copy and video, rubric and revision history, QA issues, evidence links, context snapshot, progress, failure and retry, and the final review approval.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/sebi/sebi-tasks.md.
2. Read §3 (D-10) and §7 of the plan.
3. Read technical-spec.md L214-231 and L342-350, and the T36 row; product-spec.md M5.1, M5.2, M5.5 and §5.
4. Read the W2-6, W3-9 and W4-1 through W4-6 journals.
5. Read frontend/DESIGN.md and the Next.js docs.

BUILD
1. A Results tab on the run page:
   - original vs adapted copy per placement, side by side, with each element's rationale and claim references;
   - for video runs, two players (the source, and the render via /assets/{id}/content with Range seeking) plus the sampled QA frames.
2. A rubric table (7 dimensions, score, reason, fix) and the revision history: before/after drafts with a diff, both evaluations and the dispositions.
3. QA issues by severity with their disposition. Blockers are prominent and cannot be bypassed.
4. A context snapshot viewer (GET /runs/{id}/context) showing the profile and product versions used.
5. Traceability: every major recommendation links to its artifact, finding or source through the Evidence drawer (W3-9).
6. Final review: "Approve final output", bound to the qa_report hash, shown only when the run is awaiting_final_review with no blockers. Before that, show what is missing.
7. Explicit empty, partial, blocked, failed and cancelled states everywhere.

ACCEPTANCE (Playwright, screenshots, recorded)
- The text run and the video run both show complete results.
- Every recommendation opens its evidence.
- A blocked run shows its blockers and offers no approve button.
- Approving makes the run ready.
- Frontend lint and tsc are green.

JOURNAL: journal/sebi/<date>-w5-1-t36-results-workspace.md
````

#### W5-2: Report, manifest and MP4 export · sebi · T37
**Depends on:** W5-1, W4-3 (text), W4-6 (video). **Adds a migration:** no (`export_manifest` from W1-1).

````text
CONTRIBUTOR_NAME: sebi
TASK: W5-2 in docs/plans/remaining-work-agent-plan.md: T37, a reproducible export. An HTML report, a canonical JSON manifest and the MP4, downloadable with authentication.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/sebi/sebi-tasks.md.
2. Read §3 (D-07) and §7 of the plan.
3. Read technical-spec.md L352-356, L115 and L226, and the T37 row; product-spec.md M5.3 and §5 ("download a report with all findings, rationale, and sources").
4. Read the W5-1 journal.

BUILD
1. Backend, app/modules/export/ (tags=["exports"]):
   - POST /runs/{id}/exports pins a snapshot of the exact latest artifact versions and builds:
     - a canonical JSON manifest: sorted keys, artifact ids, versions, checksums, the profile and product versions, and generated_at stored once;
     - an HTML report from a Jinja2 template with the sections of spec L354: original and adapted briefs, profile version, audience and interest mappings, all strategic sections, copy, storyboard/scene plan, evidence URLs with retrieval dates, unknowns, QA, rubric and revision history, and the generation timestamp.
   - Store the report as an asset and write an export_manifest row.
   - Watermark the report as "DRAFT" when the run is not ready.
   - GET /exports/{id}, GET /runs/{id}/exports, and GET /exports/{id}/download?file=report|manifest|video, streamed with authentication and an organization check.
2. Re-exporting the same snapshot returns identical report and manifest checksums, because the stored generated_at is used.
3. Frontend: an Export button and a downloads list on the run page; failed renders are never offered as a successful video.

ACCEPTANCE (curl plus Playwright, recorded)
- The report contains every required section, with real source URLs and dates.
- Two exports of the same snapshot have equal checksums.
- Another organization's export returns 404.
- The MP4 downloads and plays.
- lint.sh, frontend lint and tsc are green.

JOURNAL: journal/sebi/<date>-w5-2-t37-export.md
````

### Wave 6: Hardening (parallel)

#### W6-1: Tenant isolation verification and idempotent deletion · razvan · T10 (Sebi contributes controls; Alex contributes media cleanup)
**Depends on:** W2-1, W2-2, W3-2, W5-2. **Adds a migration:** possibly, for `ondelete` changes. Take the migration lane.

````text
CONTRIBUTOR_NAME: razvan
TASK: W6-1 in docs/plans/remaining-work-agent-plan.md: T10. Durable, idempotent organization and campaign deletion with immediate access revocation and full purge, plus a recorded tenant-isolation matrix across REST, MCP, workers, downloads and exports.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 (D-02, D-10) and §7 of the plan.
3. Read technical-spec.md L115, L120 and L151-155, and the T10 row; product-spec.md M11.7 and OQ-33.
4. Read journals razvan/2026-12-12-organization-model.md, razvan/2026-12-12-t08-t09-organization-rag.md, sebi/2026-12-12-meilisearch-search.md and the W0-2 and W2-2 journals.

BUILD
1. POST /organizations/{id}/deletion and POST /campaigns/{id}/deletion are human-only. They revoke access immediately (deletion_state) and create a deletion_job. GET returns the status.
2. A deletion worker with idempotent, recorded steps:
   - cancel queued and running runs (the lease and cancel checks from W2-1);
   - delete exports, assets and S3 objects, knowledge passages and indexes, Meilisearch documents, chat threads and messages, findings and source records (org-private), runs, artifacts and campaigns;
   - delete the organization rows last.
   Retries resume where the job stopped.
3. Fix the FK ondelete gaps (organization-owned tables, organization.user_id) or do explicit ordered deletes. After the organization is deleted, user deletion (W0-2's 409) succeeds.
4. Race safety: every worker re-checks the deletion state after side effects. tasks/assets.py checks only before upload today, so a late upload is deleted. Late stage outputs are discarded.
5. An isolation matrix, run with an operator script backend/scripts/verify_isolation.py (D-02). Using two organizations it checks:
   - every GET, PATCH and DELETE route with the other organization's ids: 404;
   - MCP tools and resources with a token for organization A against B's ids;
   - /assets/{id}/content and /url;
   - exports;
   - search.
   Record the full matrix in the journal.
6. Contributions: Sebi adds the deletion request and status UI in Settings; Alex confirms provider and media artifacts are removed. Coordinate through the journal.

ACCEPTANCE
- Deleting an organization with queued jobs leaves no assets, S3 objects, passages, Meilisearch documents or rows.
- Re-running the job is a no-op.
- An upload racing the deletion does not resurrect.
- The isolation matrix is all 404/403.
- lint.sh is green.

JOURNAL: journal/razvan/<date>-w6-1-t10-deletion-isolation.md
````

#### W6-2: MCP tool catalog, resources and parity · alex · T02 (part 2)
**Depends on:** W0-3, and the services from W2–W5. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: alex
TASK: W6-2 in docs/plans/remaining-work-agent-plan.md: finish T02. Expose the spec tool catalog as thin adapters over the same services as REST, add artifact resources, exclude human-only commands, and prove parity with a real MCP client.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 (D-10, D-26) and §7 of the plan.
3. Read technical-spec.md L157-212 and the T02 row.
4. Read the W0-3 journal and the service journals from W2-W5.

BUILD
1. Register these tools from spec L173-198, one per implemented service function:
   - organization_get_context; organization_propose_profile, which creates a draft only and can never approve;
   - campaign_create, campaign_get, run_start, run_get;
   - source_analyze; research_plan, research_lookup, research_search, research_fetch, research_extract, research_save_findings;
   - interests_match, interests_equivalents;
   - audience_map, market_compare, targeting_suggest;
   - strategy_propose; creative_draft, creative_evaluate, creative_revise;
   - video_render, output_validate, report_export;
   - jobs_get, jobs_cancel.
   Add the creator tools later (bonus).
   Every tool takes typed Pydantic inputs that forbid unknown fields, returns versioned outputs, enforces ownership through the token's organization, and returns job_id, run_id and status for asynchronous work.
2. Resources: outreacher://runs/{run_id}/artifacts/{artifact_id}, readable only inside the token's organization.
3. Scopes (D-26): no approve, attest or delete tool exists at all. A tool hitting a gate returns the same error code as REST (for example STRATEGY_APPROVAL_REQUIRED).
4. Extend backend/scripts/mcp_smoke.py: start a run → poll → reach awaiting_strategy_review → creative_draft fails with STRATEGY_APPROVAL_REQUIRED → a human approves in the UI → continue → read a result resource.

ACCEPTANCE
- A real client discovers every listed tool.
- The parity run behaves exactly like REST at each gate.
- Another organization's resource returns not found.
- No human-only command is reachable.
- lint.sh is green.

JOURNAL: journal/alex/<date>-w6-2-t02-mcp-catalog.md
````

#### W6-3: Observability and demo operations · razvan · T49
**Depends on:** W2-1, W2-3, W4-5. **Adds a migration:** no (`tool_call` exists).

````text
CONTRIBUTOR_NAME: razvan
TASK: W6-3 in docs/plans/remaining-work-agent-plan.md: T49. A readiness check, structured logs, cost, latency and token tracing, seed and reset commands, provider-failure rehearsal, and a runbook. No credentials or user content in logs.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 (D-02, D-21) and §7 of the plan.
3. Read technical-spec.md L513 and L534-536 (latency and metrics).
4. Read the W0-1a, W0-1b and W2-1 journals.

BUILD
1. GET /api/v1/utils/readiness checks the DB, Redis, S3/MinIO, the alembic revision against the code head, and Meilisearch (optional: "degraded", not "down").
2. JSON logging config with a request-id middleware, propagated to Taskiq tasks. Audit every log statement for secrets and content; email/service.py:46 logs the raw SMTP response.
3. The ai/messages hook (from W2-1) writes tool_call rows with provider, model, tokens, latency_ms and cost_estimate. Also record render duration.
4. GET /runs/{id}/metrics: total latency (text vs video), human wait time (from approval timestamps), tool and provider costs, and evidence coverage (supported material claims / all, plus the unknown count). Spec L536: these are workflow metrics, not ad performance.
5. Operator scripts (D-02):
   - backend/scripts/seed_demo.py: a demo organization with profile, brand, ICP and product, plus one text and one video campaign from fixtures (P-5).
   - backend/scripts/reset_demo.py: deletes the demo organization through the W6-1 deletion job.
6. A dev-only FAULT_INJECT setting with values search_timeout, fetch_blocked, llm_malformed, budget_exhausted, render_fail and duplicate_task, applied in the provider and engine layers. It is refused when ENVIRONMENT is production.
7. docs/runbook.md: start, migrate, seed, reset, provider keys, rehearsal steps and known limits.

ACCEPTANCE
- Readiness reports each dependency correctly (stop Meilisearch to see "degraded").
- Logs are JSON with request ids and contain no secrets.
- The run metrics are populated.
- Each FAULT_INJECT mode yields an actionable stage status, with no duplicate assets.
- Seed and reset work twice in a row.
- lint.sh is green.

JOURNAL: journal/razvan/<date>-w6-3-t49-observability.md
````

### Wave 7: Release

#### W7-1: P0 acceptance run · razvan (coordinator) · T48 (Sebi: UI, CRUD, export; Alex: MCP, generation, media)
**Depends on:** all P0 work packages. **Adds a migration:** no.

````text
CONTRIBUTOR_NAME: razvan
TASK: W7-1 in docs/plans/remaining-work-agent-plan.md: T48. Execute technical-spec.md §10 and product-spec.md §5 against real services and the real MCP client, record the evidence, and report honestly. Never claim the MVP is complete unless every P0 assertion passes.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3, §4 (prerequisites P-1 to P-6) and §7 of the plan.
3. Read technical-spec.md L515-536 and product-spec.md L214-242. Read every journal from W0 to W6.

DO
1. Prepare: run seed_demo.py (W6-3) and confirm readiness. Confirm P-1 to P-6; any missing prerequisite is a FAIL with its reason, never a skip.
2. Run each check in the spec §10 table (L519-532) and product §5 (L216-242):
   - organization onboarding and reuse (two campaigns, no re-entry, snapshots inspected);
   - isolation and deletion (W6-1 script plus a queued-job race);
   - the text-only path;
   - the video path (decoded, playable MP4);
   - both platform paths: a separate Instagram run and a TikTok run, using each placement's rule versions;
   - evidence and research reuse (three or more mappings or unresolved; stale findings shown on the second run);
   - strategy completeness;
   - evaluation and review (seven dimensions, at most one revision, blockers);
   - deterministic replay (same frozen input and config → same score components, gaps and report payload, with model outputs reused);
   - failure recovery (each FAULT_INJECT mode);
   - MCP parity (the W6-2 smoke script);
   - quality honesty (no invented URLs, metrics or forecasts).
3. UI flows run with Playwright (Sebi's contribution). Save screenshots, reports, manifests and MP4s under output/acceptance/<date>/.
4. Write a results table with check, PASS/FAIL, evidence path, and failure and limitation notes. Open a follow-up list per failure with its owner.

ACCEPTANCE
The journal contains the complete table and evidence paths. The MVP is declared complete only when every P0 row passes.

JOURNAL: journal/razvan/<date>-w7-1-t48-acceptance.md
````

---

## 10. Bonus wave: creators and outreach (after W4; D-19)

#### B-1: Evidence-backed creator discovery · razvan · T45 (Sebi contributes the P1 profile presentation)
**Depends on:** W0-4, W3-2, W3-8.

````text
CONTRIBUTOR_NAME: razvan
TASK: B-1 in docs/plans/remaining-work-agent-plan.md: T45, the source-creator analog discovery step for a run. Extract the source creator's campaign role from supplied campaign materials and cited public evidence, then let the user confirm or correct it. Discover target-market analogs in separate singer/musician, YouTuber and other locally well-known-person categories. Include only candidates with an easy-to-find public work email on a profile or linked public business page. Collect evidence for role fit, follower count, target-country popularity, and paid-UGC suitability; leave unsupported signals unknown.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 (D-15, D-19) and §7 of the plan.
3. Read technical-spec.md L463 and L116; product-spec.md M6 (L145-151), §7 risks and the non-goals.
4. Read journal razvan/2026-12-12-creator-model.md and the W0-4 journal.

BUILD
1. Extract the source creator's campaign role and evidence from the source brief/media analysis and relevant public research. Store it as a proposed role and require user confirmation or correction before target-market discovery.
2. Run bounded searches through W2-3 for that role in the target country, producing separate candidate lists for singers/musicians, YouTubers and other locally well-known people. Candidate handles and URLs must come from public search results or be entered manually.
3. Keep only candidates whose public profile or linked public business page clearly exposes a work email. Do not search private databases, use login-gated sources or bypass platform access controls. Use the existing profile lookup only where the public page is accessible; when blocked, record "unavailable" with the reason.
4. Store a creator_candidates artifact for the run. Each candidate has: category, handle, platform, profile URL, public work email and where it was found, follower count, evidence of target-country popularity, source-role fit notes, evidence source record ids, and paid-UGC suitability with its basis or "unknown". Link existing Creator rows where applicable.
5. Require at least 3 evidenced, contactable candidates overall or return an explicit insufficient-evidence result; do not fill category gaps with invented candidates.
6. Add a "creators" stage, run after strategy approval and outside the critical path, or a POST /runs/{id}/creators action. Choose one and record it.

ACCEPTANCE
At least 3 candidates with public work emails and evidence links, or an explicit insufficient-evidence result. Categories remain separate; target-country popularity is evidence-backed or unknown. No private contact data or access bypass. lint.sh is green.

JOURNAL: journal/razvan/<date>-b-1-t45-creator-discovery.md
````

#### B-2: Creator fit scoring · razvan · T46 (Alex supplies semantic components)
**Depends on:** B-1.

````text
CONTRIBUTOR_NAME: razvan
TASK: B-2 in docs/plans/remaining-work-agent-plan.md: T46. A fixed, evidence-backed rubric for source-role fit, content style, follower count, target-country popularity and brand safety. Keep the three discovery categories separate. Public work email is a B-1 eligibility filter, not a fit score. Missing signals stay unknown.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/razvan/razvan-tasks.md.
2. Read §3 and §7 of the plan.
3. Read technical-spec.md L464; product-spec.md M6.2.
4. Read the B-1 journal.

BUILD
1. Store a creator_scores artifact holding, per candidate, components (source_role_fit, content_style, follower_count, target_country_popularity, brand_safety) scored 0, 1 or 2. Each component has a reason and evidence ids; an unknown component is null with unknown_reason, never a default score. Popularity evidence must support relevance in the target country; total followers alone do not establish local popularity.
2. Keep singer/musician, YouTuber and other locally well-known-person results in separate groups. Rank within each group using the deterministic component total and show every reason.
3. Alex supplies model-assisted semantic judgments for role fit and content style through ai/messages; you own validation and scoring.

ACCEPTANCE
Scores are reproducible for the same inputs. Unsupported target-country popularity and demographics show "unknown". lint.sh is green.

JOURNAL: journal/razvan/<date>-b-2-t46-creator-scoring.md
````

#### B-3: Personalized outreach drafts, review only · alex · T47 (Sebi builds the editor)
**Depends on:** B-2.

````text
CONTRIBUTOR_NAME: alex
TASK: B-3 in docs/plans/remaining-work-agent-plan.md: T47. Personalized outreach drafts per selected candidate, in the target language, requesting deliverables and paid usage rights. Human review is required, and there is no send capability.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/alex/alex-tasks.md.
2. Read §3 (D-19) and §7 of the plan.
3. Read technical-spec.md L465; product-spec.md M6.4, M6.5 and OQ-12.
4. Read the B-1 and B-2 journals.

BUILD
1. Store an outreach_drafts artifact with, per candidate: subject, body, requested deliverables, paid usage rights terms to discuss, personalization grounded in the candidate's evidence (cite ids), and status draft|approved|rejected.
2. Edits go through new versions, and approval is a human action. No SMTP or DM call exists anywhere in this path; verify with grep and record it.

ACCEPTANCE
Drafts exist for the top candidates, and personalization cites evidence. There is no sending code path. lint.sh is green.

JOURNAL: journal/alex/<date>-b-3-t47-outreach-drafts.md
````

#### B-4: Creator and outreach UI · sebi · contributions to T45 (P1 profile) and T47 (editor and review)
**Depends on:** B-1, B-2, B-3.

````text
CONTRIBUTOR_NAME: sebi
TASK: B-4 in docs/plans/remaining-work-agent-plan.md: the run-level creators UI. A candidate list with evidence and fit scores, plus an outreach draft editor with approve and reject. There is no send button.

STARTUP
1. Follow AGENTS.md. Your task file is docs/spec/sebi/sebi-tasks.md.
2. Read §3 (D-19) and §7 of the plan.
3. Read the B-1 to B-3 journals and the existing components/creators/*.
4. Read frontend/DESIGN.md and the Next.js docs.

BUILD
1. A "Creators" tab on the run page with:
   - candidate cards: profile, platform, public business contact, evidence links (Evidence drawer), the fit-score components with reasons, and "unknown" badges;
   - a manual handle entry that feeds B-1.
2. An outreach editor: the draft text, editable through new versions, with Approve and Reject buttons and a clear "Drafts are not sent" note.
3. Reuse creator-card.tsx and the add-creator-panel.tsx patterns.

ACCEPTANCE
Playwright: view at least 3 candidates with evidence, edit a draft, approve it. Frontend lint and tsc are green.

JOURNAL: journal/sebi/<date>-b-4-creator-outreach-ui.md
````

#### Implementation record (2026-12-13): creator analogs

Priority is unchanged (Bonus/P2). B-1..B-4 above are not rewritten; this records what the implementation found. Journal: `journal/sebi/2026-12-13-creator-analogs.md`.

**Stage placement (B-1 left it open).** Run-level endpoints under `/campaign-workflow-runs/{run_id}/creator-analogs` plus a Taskiq job, not a LangGraph node: the source-role confirmation is a human gate and the graph currently runs with no human gates (`GATES = ()`). Results are stored as `campaign_workflow_artifact` rows `CA01` (source creator role), `CA02` (candidates with signals and evidence), `CA03` (outreach drafts); the role confirmation is a `campaign_workflow_approval` row with gate `creator_role`. No migration.

**Mismatches between the plan and the code**
- D-14 / W2-3 / P-4 describe a `SearchProvider` protocol with a Brave adapter (`BRAVE_SEARCH_API_KEY`). Neither exists. The configured provider is `OpenAIWebSearchClient` (OpenAI Responses web_search): 6 calls per client, at most 6 cited sources per call, HTTPS only; each excerpt (<= 900 chars) is a provider summary, not page text; its instructions are hard-coded.
- B-1 says creator lookups use the creators service with impersonation off behind `CREATOR_LOOKUP_IMPERSONATION=false`. That setting does not exist; `creators/service.py` always uses `curl_cffi` Chrome impersonation and embedded profile JSON. Discovery does not call it; Instagram, TikTok, Facebook, X, YouTube and LinkedIn pages are recorded as not publicly readable.
- B-2 defines four components (topic, style, audience_evidence, brand_safety) scored 0/1/2. The agreed spec needs five separate signals (role/topic, style, followers, local popularity, brand safety), each with evidence or "unknown". Implemented as five rated signals without a summed score and without a separate `creator_scores` artifact.
- The plan's `ArtifactKind` enum (`creator_candidates`, `creator_scores`, `outreach_drafts`) does not exist; artifacts are keyed by `node_id`.
- `PublicWebResearchClient.fetch` cannot verify emails: it replaces them with `[email removed]`, drops header/footer/nav text and can fall back to browser rendering. A separate bounded reader (`infrastructure/research/contact_pages.py`) uses the same transport through `fetch_public_document`, with no rendering. `public_web.py` has no robots.txt check; only the new reader checks it.
- Email verification limit: an address counts only when found verbatim on a page fetched by plain public HTTPS GET, on a page whose host or title names the creator or on a contact page linked from it. Website ownership cannot be proven beyond that; creators whose email is only on social profiles (or behind YouTube's captcha) are excluded.
- Alex's attempt (`7e81bb7`) and its revert (`84605be`) exist only on `origin/production`; `origin/main` never contained them. The rebuild uses new file paths on a branch from `origin/main`, so no revert-of-revert is involved.
- N02/N03/N04 payloads carry no speaker or person identity. The source creator is identified only when named in copy, transcripts or on-screen text; otherwise the status is "unknown" and the role is entered manually.
- `record_human_approval` hard-codes its gate list, so the `creator_role` approval row is inserted by the creator_analogs repository (gate and decision are plain string columns). Draft approve/reject is stored on the draft inside CA03.
- `ResearchService.record_web_citations` dedupes by URL without country scope, appends a payload on every call and needs the requesting `User`; the job loads that user. The known `fetch_source` gap (canonical URL can overwrite `url`, possible duplicate source records) is unchanged.
- Product spec M6 marks influencer discovery as "Remains P0 to P1" while D-19 and the acceptance list schedule it as Bonus. Left unchanged.
- The generated frontend client on main already lags the backend (`CampaignWorkflowExport.approval_id` nullable, `schema_version` `n26.export.v2`); regenerating includes that drift.

---

## 11. P1/P2 backlog prompts (after W7, or when an owner has no P0 work left)

These prompts are shorter. Each one has the same startup as above: AGENTS.md, the owner's task file, §3 and §7 of this plan, and the spec row named in it.

#### P1-1: Website and guideline candidate extraction · alex · T14 (P1)
````text
CONTRIBUTOR_NAME: alex
TASK: P1-1 in docs/plans/remaining-work-agent-plan.md: T14.

STARTUP: AGENTS.md (docs/spec/alex/alex-tasks.md); plan §3/§7; technical-spec.md T14 row (L400) and product-spec.md M11.8.

BUILD
1. Extract candidate profile fields from the organization website, fetched with the W2-3 safe fetcher (Razvan supplies permitted retrieval), and from the uploaded brand guide (the existing pdftotext extraction in organization_knowledge).
2. Every candidate is stored as a draft proposal with its source excerpt.
3. Sebi's UI shows the candidates for explicit acceptance into a new draft profile version. A candidate never enters approved context automatically.

ACCEPTANCE: candidates appear with sources; accepting one creates a draft version; nothing is auto-approved.

JOURNAL: journal/alex/<date>-p1-1-t14-candidate-extraction.md
````

#### P1-2: Invitations, roles and membership · sebi · T15 (P1)
````text
CONTRIBUTOR_NAME: sebi
TASK: P1-2 in docs/plans/remaining-work-agent-plan.md: T15 (D-08 deferral ends here).

STARTUP: AGENTS.md (docs/spec/sebi/sebi-tasks.md); plan §3/§7; technical-spec.md T15 row (L401) and L105; product-spec.md M11.9 and OQ-28.

BUILD
1. Add a membership table with roles owner, editor and viewer (migration lane). Backfill one owner per organization.
2. Add the invitation lifecycle: create (email via the existing queued email), accept, revoke and expire.
3. Replace every `Organization.user_id == user` check with a membership-and-role check in a shared dependency.
4. Reject forbidden role actions: viewers cannot mutate, and only owners approve or delete.
5. Add the UI in Settings.
6. Razvan reviews the authorization changes (T10 boundary).

ACCEPTANCE: invite → accept → role-limited access; revoking removes access immediately; the isolation matrix from W6-1 still passes.

JOURNAL: journal/sebi/<date>-p1-2-t15-membership.md
````

#### P1-3: Source/target comparison and versioned overrides · sebi · T25 (P1)
````text
CONTRIBUTOR_NAME: sebi
TASK: P1-3 in docs/plans/remaining-work-agent-plan.md: T25.

STARTUP: AGENTS.md (docs/spec/sebi/sebi-tasks.md); plan §3/§7; technical-spec.md T25 row (L421); product-spec.md M2.4.

BUILD
1. Show a source vs target audience comparison view.
2. User overrides of segment fields are saved as new artifact versions.
3. A material override invalidates downstream artifacts: mark them superseded and return the run to strategy review, using the W2-1 and W3-8 mechanics.

ACCEPTANCE: an override creates a version, downstream artifacts are marked superseded, and the run requires re-approval.

JOURNAL: journal/sebi/<date>-p1-3-t25-overrides.md
````

#### P1-4: Corroboration, contradictions and cultural review · razvan · T26 (P1)
````text
CONTRIBUTOR_NAME: razvan
TASK: P1-4 in docs/plans/remaining-work-agent-plan.md: T26.

STARTUP: AGENTS.md (docs/spec/razvan/razvan-tasks.md); plan §3/§7; technical-spec.md T26 row (L432); product-spec.md M3.5 and M3.6.

BUILD
1. Corroboration counts only independent sources. Detect copies by content hash, near-duplicate text and the same publisher.
2. Contradicting findings form a conflict_group shown in the UI.
3. Add a nuanced cultural and translation review flag set for the reviewer (P-6).

ACCEPTANCE: copied sources do not raise corroboration; contradictions are visible; and the second run of W7-1 shows them.

JOURNAL: journal/razvan/<date>-p1-4-t26-corroboration.md
````

#### P1-5: Strategic angle alternatives · alex · T27 (P1)
````text
CONTRIBUTOR_NAME: alex
TASK: P1-5 in docs/plans/remaining-work-agent-plan.md: T27.

STARTUP: AGENTS.md (docs/spec/alex/alex-tasks.md); plan §3/§7; technical-spec.md T27 row (L477); product-spec.md M8.7.

BUILD
1. Generate 2-3 strategic angles, scored with the W4-2 rubric dimensions.
2. Store the selected angle and its tradeoffs as artifacts.
3. Make no performance forecasts; reject them if the model produces any.

ACCEPTANCE: the angles are stored with scores and tradeoffs, and the selection is persisted.

JOURNAL: journal/alex/<date>-p1-5-t27-angles.md
````

#### P1-6: Historical interest scoring pipeline · razvan · T29 (P1 architecture enhancement)
````text
CONTRIBUTOR_NAME: razvan
TASK: P1-6 in docs/plans/remaining-work-agent-plan.md: T29.

STARTUP: AGENTS.md (docs/spec/razvan/razvan-tasks.md); plan §3/§7; technical-spec.md L233-277 and the T29 row (L433); journal razvan/2026-12-12-interest-matching-engine.md.

BUILD
1. Build a raw → normalize → score → publish pipeline over interest_observation, interest_score and interest_profile (migration lane), with optional connectors.
2. Implement the spec formulas (equivalence-v1 weights, durability with STL period 12 and at least 36 points, the single-source cap of 0.5), with calibration and holdout fixtures as operator data and versioned profiles.
3. P0 must keep working without this pipeline.

ACCEPTANCE: the same inputs give the same versioned scores; the P0 qualitative path is unchanged when the pipeline is off.

JOURNAL: journal/razvan/<date>-p1-6-t29-historical-scoring.md
````

#### P1-7: Alternate hooks and angles with a test hypothesis · alex · T38 (P1)
````text
CONTRIBUTOR_NAME: alex
TASK: P1-7 in docs/plans/remaining-work-agent-plan.md: T38.

STARTUP: AGENTS.md (docs/spec/alex/alex-tasks.md); plan §3/§7; technical-spec.md T38 row (L444); product-spec.md M4.5 and M10.7.

BUILD
Generate alternate hooks and angles, each with a test hypothesis and a suggested KPI. They are labeled as hypotheses, and no improvement claim is made without measurement. Store them as artifacts and show them in the W5-1 workspace (Sebi).

ACCEPTANCE: the variants carry hypotheses and KPIs, and no unmeasured improvement claims appear.

JOURNAL: journal/alex/<date>-p1-7-t38-variants.md
````

#### P1-8: Configurable granular review gates · sebi · T39 (P1)
````text
CONTRIBUTOR_NAME: sebi
TASK: P1-8 in docs/plans/remaining-work-agent-plan.md: T39.

STARTUP: AGENTS.md (docs/spec/sebi/sebi-tasks.md); plan §3/§7; technical-spec.md T39 row (L456); product-spec.md M5.4 and OQ-11.

BUILD
1. Add per-organization settings for extra gates after audience, research and creative.
2. Configure them through the W2-1 stage registry (requires_approval_of); coordinate the engine side with Razvan.
3. The baseline profile, strategy and final approvals always remain.

ACCEPTANCE: enabling the audience gate pauses the run after the audience stage; the baseline gates cannot be disabled.

JOURNAL: journal/sebi/<date>-p1-8-t39-granular-gates.md
````

#### P1-9: Packaged archive export · sebi · T40 (P1)
````text
CONTRIBUTOR_NAME: sebi
TASK: P1-9 in docs/plans/remaining-work-agent-plan.md: T40.

STARTUP: AGENTS.md (docs/spec/sebi/sebi-tasks.md); plan §3/§7; technical-spec.md T40 row (L457) and L354; product-spec.md M5.6.

BUILD
Build an archive (zip) containing the MP4, SRT/VTT subtitles generated from the scene plan, the copy, the report and the manifest, with sha256 checksums. Download it through the W5-2 routes.

ACCEPTANCE: the archive contents match the manifest checksums, and re-export is reproducible.

JOURNAL: journal/sebi/<date>-p1-9-t40-archive.md
````

#### P1-10: Blinded comparison review · sebi · T41 (P1)
````text
CONTRIBUTOR_NAME: sebi
TASK: P1-10 in docs/plans/remaining-work-agent-plan.md: T41.

STARTUP: AGENTS.md (docs/spec/sebi/sebi-tasks.md); plan §3/§7; technical-spec.md T41 row (L488); product-spec.md M9.4 and OQ-13/26.

BUILD
1. Build a blinded review UI that presents the original, a literal translation (generated with the copy model in a "literal" mode, coordinated with Alex) and the reconstruction, in random order.
2. Store preferences and reasons.
3. Display small-sample limitations prominently.

ACCEPTANCE: the review is blinded, responses are stored, and the limitations are shown.

JOURNAL: journal/sebi/<date>-p1-10-t41-blinded-review.md
````

#### P1-11: Performance metric import and descriptive comparison · sebi · T42 (P1)
````text
CONTRIBUTOR_NAME: sebi
TASK: P1-11 in docs/plans/remaining-work-agent-plan.md: T42.

STARTUP: AGENTS.md (docs/spec/sebi/sebi-tasks.md); plan §3/§7; technical-spec.md T42 row (L506) and L298 (metric formulas); product-spec.md M10.8.

BUILD
1. Import metrics from CSV against the campaign metrics schema from W1-2, with definitions and attribution notes.
2. Use denominator-safe calculations (CTR and CVR are null when the denominator is 0).
3. Show descriptive comparisons only, with no causal uplift claims.

ACCEPTANCE: the import validates; zero denominators give null; the UI carries the "descriptive, not causal" label.

JOURNAL: journal/sebi/<date>-p1-11-t42-metrics.md
````

#### P2-1: Public-ad URL import · razvan · T16 (P2)
````text
CONTRIBUTOR_NAME: razvan
TASK: P2-1 in docs/plans/remaining-work-agent-plan.md: T16.

STARTUP: AGENTS.md (docs/spec/razvan/razvan-tasks.md); plan §3/§7; technical-spec.md T16 row (L412); product-spec.md M1.6.

BUILD
Import a public ad from a permitted URL through the W2-3 safe fetcher, with provenance and access/rights checks. Inaccessible input returns a clear SOURCE_UNAVAILABLE error. No login bypass.

ACCEPTANCE: a permitted URL creates an input version with its provenance; a blocked URL gives a clear error.

JOURNAL: journal/razvan/<date>-p2-1-t16-url-import.md
````

#### P2-2: Audience-size adapter · razvan · T28 (P2)
````text
CONTRIBUTOR_NAME: razvan
TASK: P2-2 in docs/plans/remaining-work-agent-plan.md: T28.

STARTUP: AGENTS.md (docs/spec/razvan/razvan-tasks.md); plan §3/§7; technical-spec.md T28 row (L422); product-spec.md M2.5.

BUILD
Build an audience-size adapter with population, time and coverage definitions. The result is "unknown" without reliable data. Never extrapolate fabricated totals.

ACCEPTANCE: sizes appear only with sourced definitions; otherwise "unknown" with a reason.

JOURNAL: journal/razvan/<date>-p2-2-t28-audience-size.md
````

#### P2-3: Licensed or user footage replacement · alex · T43 (P2)
````text
CONTRIBUTOR_NAME: alex
TASK: P2-3 in docs/plans/remaining-work-agent-plan.md: T43.

STARTUP: AGENTS.md (docs/spec/alex/alex-tasks.md); plan §3/§7; technical-spec.md T43 row (L445) and L328; product-spec.md M4.6.

BUILD
Add a "replace" scene-plan operation using licensed or user-uploaded footage that carries asset_rights. It needs provenance, a rights gate and render validation. Generative footage stays out of scope.

ACCEPTANCE: a replaced scene renders with rights recorded; missing rights give RIGHTS_REQUIRED.

JOURNAL: journal/alex/<date>-p2-3-t43-footage-replacement.md
````

#### P2-4: Multi-format layouts and per-placement QA · alex · T44 (P2)
````text
CONTRIBUTOR_NAME: alex
TASK: P2-4 in docs/plans/remaining-work-agent-plan.md: T44.

STARTUP: AGENTS.md (docs/spec/alex/alex-tasks.md); plan §3/§7; technical-spec.md T44 row (L446); product-spec.md M4.7.

BUILD
Add layout templates per placement (9:16, 4:5, 1:1). Render each export independently, with independent W4-6 QA per placement.

ACCEPTANCE: each format renders and passes its own QA independently.

JOURNAL: journal/alex/<date>-p2-4-t44-multi-format.md
````

---

## 12. Change log

| Date | Change |
|---|---|
| 2026-12-12 | First version, generated from the full audit of `91827ce`: 5 parallel audit subagents, live checks in the compose stack, and 51 journals cross-checked. |
