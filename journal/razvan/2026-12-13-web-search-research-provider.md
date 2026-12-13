# 2026-12-13 — OpenAI web-search research provider for N07–N12

Contributor: razvan. Task: give the research nodes N06–N12 a cited, country-scoped evidence source next to Wikipedia. Before this, N07 returned no country-scoped records, N09 and N10 had no input, and N12 always reported `insufficient_evidence` with "No approved CTA was supplied".

## What changed

1. **New adapter** `backend/app/infrastructure/research/openai_web_search.py`, version `openai-web-search-v1`, provider `openai`, model `settings.AI_MODEL`.
   - It calls the OpenAI Responses API with `tools=[{"type":"web_search","user_location":{country}}]`.
   - Only `url_citation` annotations count as sources. Each one becomes a record with: the canonical HTTPS URL (tracking params such as `utm_*`, `fbclid` and `gclid` and the fragment are stripped), title, publisher (the host), and an excerpt. The excerpt is the answer paragraph that holds the citation, prefixed `[retrieved YYYY-MM-DD; CC]`.
   - Text without a citation is dropped.
   - Guards:
     - Off-category citations are dropped. The passage must contain one of the category terms, which are derived from the terms shared by at least two planned queries.
     - For `offer_fit` and `competitors`, a passage whose newest year is before the current year, or that has no year, is dropped.
     - The instructions require the search to check which currency is in force on today's date and to put a date on every finding.
     - Drop counts are reported as N07 warnings.
   - Limits: at most 6 calls per run, a semaphore of 3, a 45 s timeout per call, no SDK retries, and at most 6 sources per call.
   - Errors are returned as typed `AppError`s: `web_search_timeout`, `web_search_provider_error`, `web_search_not_configured`.
2. **Persistence:** `ResearchService.record_web_citations` (`app/modules/research/service.py`) writes each citation as an org-private `source_record` with `source_type="web"` and a fresh immutable `raw_payload`. The payload holds the query, area, country, provider, model, excerpt and answer hash. All of this is committed before N07 returns, so N08–N12 only ever see persisted source ids.
   - The new `SourceType.WEB = "web"` value fits the existing `varchar(9)` column, so no migration is needed.
3. **N07 wiring** (`nodes/evidence_services.py`):
   - Web search is a second permitted provider; Wikipedia is kept.
   - Web search runs once for each of `offer_fit, competitors, audience, consumer_psychology, interests`. Wikipedia then gets whatever is left of `remaining_queries`.
   - The query and fetch totals stay within the reservation N07 already makes through `reserve_budget/settle_budget`. Web citations count as fetches.
   - An area is `available` only when it has a fetched source whose `country_code` matches the target country.
   - `creative_conventions` stays `unknown`: web search cannot see paid ad creatives.
   - `platform_policy` stays with N11.
   - Metadata now records provider `openai+wikipedia`, the model, tokens, queries, fetches and model calls.
4. **First-party offer and CTA** (`research_service_adapter.py::_base_input`):
   - The org product record and the source copy, both frozen in the N01 snapshot, are now added as an evidence item of the new kind `product_record`. Its evidence id is the persisted N01 artifact id.
   - `first_party_offer_claims` pulls these out deterministically, as `approved_claims`:
     - CTA: the source-copy sentence plus the ticket URL `tickets.beach-please.ro`
     - price: `from 189 EUR`
     - currency: `EUR`
     - age: `Ages 14+`
   - Before this, `approved_claims` was hard-coded to `[]`, which is why N12 always said "No approved CTA was supplied".
   - No prompt change was needed: N12's code already reads `approved_claims`.
5. **N10 currency guard** (`_enforce_sale_currency`):
   - Price and currency stay in the currency tickets are sold in, cited to the product record.
   - A converted figure is kept only if its cited evidence contains a dated exchange rate.
6. **Structured-output fix:**
   - `_structured_call` now appends the response model's JSON Schema to the system message. The prompt only named the schema.
   - Once N10 actually reached the model, every N10 call failed with `offer_decisions: Input should be a valid list`. N08 failed in the same way some of the time (`motivation_analogues.N.motivation`). Both were latent bugs.
7. **N12 context trim:** a third trim step replaces the upstream N05–N07 payloads with their per-area status, because those sources are already listed in `evidence`. Without it, N12 failed with `campaign_research_context_too_large` once web sources existed.
8. **N09:** behaviour is unchanged on purpose. No source is marked `competitor_creative`, so creative conventions stay `insufficient_evidence`. The web competitor, event and price sources reach N10 and N12 as general sources.

## Files touched
- `backend/app/infrastructure/research/openai_web_search.py` (new)
- `backend/app/modules/research/enums.py`, `backend/app/modules/research/service.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/evidence_services.py`
- `backend/app/infrastructure/workflows/campaign_generation/research_service_adapter.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/research_contracts.py` (`EvidenceItem.kind` += `product_record`)
- `backend/app/infrastructure/workflows/campaign_generation/artifacts.py` (`EvidenceReference.kind` += `product_record`)

No creative modules or prompt files were touched, and `graph.py` was not edited.

## Architecture decisions (Razvan)
- New provider contract `openai-web-search-v1` and new `SourceType` value `web`.
- `product_record` evidence kind added to the `EvidenceItem` and `EvidenceReference` Literals. This widening is backward compatible.
- Web-sourced `RetrievedSource.country_code` means **research scope**, the country the search was scoped to. It does not mean the page's origin. Example: a BG-scoped source can describe the Romanian festival.
- The JSON Schema is now sent with every N08–N12 structured call. This is a code/config change; no prompt file changed. Service versions were bumped so earlier artifacts are not reused as equivalent: N07 `campaign-evidence-n07-v2` and N08–N12 `campaign-research-n0X-v2`. The bump landed after the live runs, so those runs still record `-v1`.

## Checks
- `ruff check`, `ruff format` and `mypy` on all touched files pass, with no new mypy errors.
- Live slice: `scripts/run_campaign_pipeline.py --campaign-id <child> --country <CC>`. This is the full composed graph (the production Taskiq code path). Each run pauses at the N13 strategy gate (`awaiting_strategy_approval`). That counts as N13 activity, though it wrote no attempt row and no `campaign_workflow_approval` row. Reruns resumed the same runs after each fix, so N07 executed 2–3 times per run.

| Run (test) | Target | N07 sources (web-cited / Wikipedia) | N08 | N09 | N10 currency decision | N11 | N12 |
|---|---|---|---|---|---|---|---|
| ea948a8c-489a-4e55-8d7a-bc34480b71d1 | EN→RO | 21 / 0 (all 5 web areas available) | available | insufficient_evidence | keep **EUR**, `from 189 EUR`; cites N01 product record 5801139f… and web source 0226aa7d… | unverified | insufficient_evidence |
| 4e6634cb-aafb-4b14-bedc-999747a86e36 | EN→BG | 20 / 0 | available | insufficient_evidence | keep **EUR** (cites product record b190386f…). The euro in Bulgaria is confirmed by persisted source a55a6bb8… (minfin.bg, "euro official from 1 Jan 2026") | unverified | insufficient_evidence |
| 343c6452-9a43-4a49-99c9-33ef3313ba03 | RO→US | 21 / 0 | available | insufficient_evidence | keep **EUR**, `from 189 EUR` (product record b2d74158…) | unverified | insufficient_evidence |

In all three, N12 now carries the CTA `… beach-please.ro, from 189 EUR. → tickets.beach-please.ro`, and the "No approved CTA" warning is gone. What still blocks `ready`:
- N09 is `insufficient_evidence`: no accessible competitor creative is cited.
- N11 is `unverified`: no official placement dataset, and no platform or placement is selected.

The N12 completeness rule treats both as incomplete. I did not loosen it; that is Razvan's call.

Second-Short runs, all paused at N13 with N12 `insufficient_evidence`:
- 1ced8dfb-5052-4398-bdd1-44a18dd6872c (RO): 14 web sources
- d3afbf7a-05dc-4672-ac5a-a37ebc2f995c (BG): 22 web sources
- 7478782a-5cbc-418c-80cd-36a2c4e94507 (US): 25 web sources

**Test-run side effects for cleanup. These runs carry no test marker. Nothing was deleted.**
- 6 `campaign_workflow_run` rows (ids above), with their attempts, artifacts and settled `campaign_workflow_budget_entry` rows. Per run that is up to 15 queries, 71 fetches, 22 model calls and about 143k tokens.
- `campaign_country_generation` rows: BG `c252df97-234f-4c7b-980f-f8d1a2e47cee` and US `5969643a-0287-405d-ad0d-d87ac812f7a8` were **created** by the runner (`ensure_generations`). RO `f42aef33-bfd1-4a7d-af42-9841da677dca` already existed. All three are now `running`.
- 4 `campaign_short_generation` rows were created at 23:42 and are now `running`: 7f80af1f…, d5761f67…, 7d5d553b…, 36adbf15….
- About 200 org-private `source_record` rows of type `web`, plus their `raw_payload` rows.

## Interest catalog finding
- `prepare_n08_input` uses only roles with `status == "reviewed"` for the **source** country. The English campaign's source country is GB; the Romanian one's is RO.
- The DB holds 20 roles, all `draft`, spread across RO, US, DE and FR: football, Black Friday, Christmas markets, coffee, plus Martisor (RO), Oktoberfest (DE), Thanksgiving and American football (US).
- There are **no BG or GB roles**, no music, festival or hip-hop entities, and **zero reviewed roles**. So the catalog is always empty.
- The run-to-run variation came from N08 failing on structured output, not from the data.
- The existing seeder `app/alembic/seeders/seed_interests.py` seeds only drafts, on purpose (human review is required), and covers US, RO, DE and FR. I added no catalog data.
- Gap: festival, hip-hop and live-music entities and roles for RO, BG, DE, US and GB, plus a human review step that promotes them to `reviewed`.

## Limitations / follow-ups
- `record_web_citations` reuses `source_record` by URL alone and sets `country_code` only on create. In the last hour, 29 of 322 N07 artifact source entries have a scope that differs from the stored record's `country_code`, for shared URLs such as beach-please.ro. The true scope is in `raw_payload.request_params` and in the artifact.
- The relevance guard is lexical (category terms) plus instructions to the model. It cannot catch a page the model mislabels if the passage still contains a category word.
- Web tokens (about 50–85k input per N07) are recorded in metadata but are not reserved against the run's `tokens` budget. Only `queries` and `fetches` are reserved.
- The CTA value concatenates the source-copy sentence and the ticket URL in the source language. Localization is left to the creative nodes.
- The N10 model sometimes cites only the product record for currency, even when a currency source exists (BG).
- N12 cannot reach `ready` until N09 has real creative evidence and N11 has an official placement dataset, or until the completeness policy changes.
