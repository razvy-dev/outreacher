# Campaign pipeline: end-to-end quality report

Author: razvan (integration lead) · Date: 2026-12-13 · Branch: `sebi7`

> Work in progress. The sections below are filled in as each run finishes. The
> debug pass is final; the per-country results are added after the real runs.

## 1. What was tested

- **Pipeline:** the composed LangGraph graph N01–N26. Each run covers one
  (country, source Short) pair. Runs are driven through the real job path:
  `start_generation` → outbox → scheduler → Taskiq worker. The N13 and N25 gates
  are approved through `CampaignWorkflowService.record_approval`, which is the
  same code as `POST /campaign-workflow-runs/{id}/approvals`. Each approval
  enqueues the outbox resume job.
- **Test data:** the existing demo organisation (NIBIRU, product
  "Beach, Please! 2027") and its source reels.
  - English source campaign `656a1ee3…` → child `f576b886…`, targets **RO**,
    BG, DE.
  - Romanian source campaign `43ae48b6…` → child `7d16fafd…`, targets **US**,
    GB.
- **Providers:**

  | Use | Provider and model |
  |---|---|
  | Text reasoning (N04, N06, N08, N10, N12, N14, N15, N17, N18) | OpenAI `gpt-5.4`, falling back to `gpt-5.2` then `gpt-4.1` on rate limits |
  | Video understanding (N03, N23) | Gemini `gemini-3.5-flash`, falling back through 3.8/3.7/3.5-lite/3.1-lite |
  | Embeddings (N05) | OpenAI `text-embedding-3-small` (1536-d) |
  | TTS (N19) | ElevenLabs `eleven_multilingual_v2`, falling back to OpenAI `gpt-4o-mini-tts` |
  | Rendering and QA | FFmpeg |

## 2. Debug pass (EN → RO, Reel 01): defects found and fixed

One debug run was re-executed until every node passed. Each row below is a
defect the real data exposed. The run was then deleted so the report runs
start with a clean budget. Its "before" render is kept at
`output/pipeline/debug-before-RO-reel01.mp4`.

| # | Node | Symptom | Root cause | Fix |
|---|---|---|---|---|
| 1 | N01 | `SNAPSHOT_BLOCKED source_shorts_mismatch` | A per-Short run carries one Short; the snapshot compared it with all source Shorts | A focus run must be a subset of the source Shorts and freezes only its own media |
| 2 | N08 | `context_too_large` | Research context capped at 8,000 characters | Cap raised to 48,000 characters (gpt-5.4 context is far larger) |
| 3 | N08 | `structured_output_failed` | `max_completion_tokens=1500` also covers the reasoning tokens of a reasoning model, so the output was truncated | Output cap raised to 12k/16k, timeout to 120 s, one JSON repair retry, provider error detail kept |
| 4 | N12 | `budget_exhausted` | The run budget (24 calls / 50k tokens) is frozen per run and adds up across retries | Budgets set to 120 calls / 500k tokens, 60 queries / 120 fetches |
| 5 | N12 | schema mismatch (`brand_constraints` not a list) | The model returned a string or an object for list fields | Before-validator converts a string or object into a list |
| 6 | N03 | `provider_error` (Gemini 5xx) | No retry on transient 5xx | Backoff, then rotate to the next Gemini model |
| 7 | outbox | `DetachedInstanceError` in the dispatcher | ORM rows were used after their session closed | Plain `(id, task_name)` values are read while the session is bound |
| 8 | N13 → N14 | Creative nodes ran in 1 ms with "strategy_not_ready" | N13 wrote no `node_outputs`; N12 was `insufficient_evidence` | N13 now publishes its decision. A human-approved `insufficient_evidence` strategy runs in **conservative mode** |
| 9 | N17 | Price and ticket URL flagged as "unsupported" | The evaluator never saw the organisation's product record | `evaluate_draft` v1.1 receives first-party product facts (`landing_page_facts`) |
| 10 | N18 | `blocked` after a successful revision | A critical issue the re-evaluation downgraded to a warning still counted as unresolved | N18 blocks only on issues the re-evaluation still rates critical |
| 11 | N22 | `failed: placement unverified` on every run | N11 is always unverified (campaigns carry no platform yet) | Reported as a warning, as N16 does; left to the human final review |
| 12 | N20/N21/N23 | Captions collide with the burned-in English text, overflow their box, and read at 30–81 chars/s | Captions had no backing box, no auto-fit and no reading-speed rule | Handed to two agents (render and creative); see §4 |
| 13 | N20 | Voiceover 24.1 s against a 15.1 s video, so the source audio was kept | N14 had no duration budget for `voiceover_text` | Handed to the creative agent; see §4 |
| 14 | N15/N23 | Source poster names an artist from a past edition ("KEN CARSON") while the strategy says the line-up is unannounced | No check of source on-screen text against the strategy | Handed to the creative agent: such scenes are dropped or covered |

The semantic reviewer (N23, Gemini video) caught #12 and #14 on its own,
both with high confidence. That is the strongest quality signal in the debug
pass.

## 3. Research layer: why N12 is `insufficient_evidence`

In every pass:

- N07 (Wikipedia REST) returned no country-scoped records.
- N09 had fewer than two competitor creatives ("encyclopedia text does not
  qualify").
- N10 had no target-country records, so currency and offer stayed `unknown`.
- N11 had no platform or placement selected.

N12 therefore reports `insufficient_evidence` and writes a conservative,
fact-only strategy. That strategy is honest: it lists contradictions and
unresolved claims, and it forbids naming unannounced artists or promising
discounts. **The research layer is the main quality gap.** Fixing it needs a
real market or ad-library source, which is not configured.

## 4. Real runs

_To be filled in: per country × Short, a node status table, the final copy, a
check of the rendered MP4 (frames, voiceover language, CTA), rubric scores,
and the human-review notes._

## 5. Decisions taken

_To be completed at the end._
