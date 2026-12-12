# Demo account for judging — Beach, Please! (Nibiru)

- **Contributor**: sebi
- **Task**: demo/judging preparation (not in the task file) — one account with data for every feature, using Beach, Please! (Costinești, stațiunea Nibiru) as the example client.

## What changed and why

- Added `backend/scripts/seed_demo_account.py`, an idempotent stdlib-only seeder (runs with macOS Python 3.9) that drives the HTTP API: signup → organization → profile → brand (with a Markdown brand guide) → 2 ICPs → 3 products with EUR price tiers → 3 campaigns → optional short → creators from live search → Wikipedia research → search reindex → knowledge refresh → demo chat thread. Takes `--api-url`, so the same login can be created on Railway. Credentials live in `backend/scripts/demo_assets/demo_account.json`; a summary is written to `DEMO_ACCOUNT.md` (both git-ignored).
- Added `backend/scripts/demo_assets/ghid-brand-beach-please.md` (brand voice, mandatory disclaimers, prohibited topics, targeting rule) so the RAG chat has rules to cite.
- Event dates 7–11 July 2027 come from the verified @beachplease Instagram/TikTok bios. Prices are demo placeholders in EUR, labelled as such.
- Local DB was behind code (`c7a3e9d1b6f4` vs head `ba369450abd5`): ran `alembic upgrade head`, `seed_markets` and `seed_interests`.

## Bug fixes (small, unblocking — raise with Razvan)

1. `organization_knowledge/service.py`: `_canonical_sources` called `.value` on ICP list fields (`group_types`, `platforms`, `discovery_channels`) that load from JSON as plain strings, so knowledge refresh and every chat message crashed with 500 for any org whose ICP has those fields. Added a tolerant `_enum_value` helper.
2. `organization/router.py`: `GET /organizations/` used `model_validate`, which drops `additional_language_codes`; the settings page therefore showed only the primary language, and saving settings would erase the additional languages. The list now uses `service.to_public`.

## Architectural decisions

None introduced. Flag for Razvan: the backend `Dockerfile` CMD starts only uvicorn, so Railway runs no `alembic upgrade head` or seeders at deploy; `seed_markets` / `seed_interests` are not run by `scripts/prestart.sh`, so a fresh deploy (Railway) has an empty market picker and the profile step cannot pick markets.

## Checks

- `ruff check`, `ruff format --check` on touched files; `mypy` on the two app modules — passed.
- Built-in browser on localhost:3000 as the demo user: login, onboarding gate passed, sidebar campaigns, campaign wizard steps 1–3, influencers (official @beachplease TikTok 1.8M / Instagram 670.4K), settings tabs Organization/Profile/Brand/ICPs, typo-tolerant search, chat page, add product page — no console errors.

## Known limitations / handoffs

- `OPENAI_API_KEY` (and `ANTHROPIC_API_KEY`, `ELEVENLABS_API_KEY`) in local `backend/.env` are placeholders: knowledge refresh/RAG chat return 503 and short transcription would be skipped. With real keys, re-run the script to index and fill the demo chat thread.
- The 10 Beach, Please! reels the user downloaded were moved to `backend/scripts/demo_assets/reels/` (git-ignored) and uploaded as shorts, round-robin over the 3 campaigns; all 10 assets reached `ready` and signed URLs serve `video/mp4`. Transcripts are empty: the ElevenLabs key is a placeholder, and `shorts.transcribe` retries only 8×5 s, which is shorter than a multi-file S3 upload takes, so transcription gave up before the assets were ready (flag for the owner of `infrastructure/tasks/shorts.py`).
- No logo yet: drop `logo.png` into `backend/scripts/demo_assets/` and re-run.
- Campaign calendar (wizard step 3) is not persisted; the UI says so.
- Live creator search saved a look-alike fan account the first time (`save-first` takes the first hit); the script now keeps only exact handle matches.

## Update — demo switched to NIBIRU (same day)

- At the user's request the demo organization is now **NIBIRU** (the resort), account `demo.nibiru@example.com`; credentials in `backend/scripts/demo_assets/demo_account.json`, summary in `DEMO_ACCOUNT.md`.
- Data is taken from nibiru.net (Dec 2026): season 24 Jun – 5 Sep 2027, 7 products (Promenada Any-Day + 6 Arena festivals with official lineups), 4 campaigns, 3 ICPs, 6 IAB markets, ISIC 9321, colours/font from the site's CSS, official logo (`demo_assets/logo.svg`, extracted from the site header), brand guide `ghid-brand-nibiru.md` (hours, access, age policy, festival table). RON prices converted to EUR at the BNR rate of 10.12.2026 (5.3497), RON kept in descriptions.
- Creators are configured per platform (`instagram:nibiru.universe`, `tiktok:nibiru`), because Instagram `@nibiru` belongs to someone else.
- Beach, Please! material moved to `demo_assets/beach-please/` (reels, guide, old credentials); the Beach, Please! account still exists in the local DB but the script no longer seeds it.
- Browser check as the NIBIRU user: login, brand tab with logo.svg, organization languages (2), influencers, typo-tolerant search — no console errors.
- Added Beach, Please! inside NIBIRU: product "Beach, Please! 2027" (7–11 Jul 2027, from €189 as shown on beach-please.ro) and campaign "Beach, Please! 2027 la NIBIRU"; campaigns flagged `reels: True` receive the reels in `demo_assets/reels/`. All 10 reels uploaded to that campaign, assets `ready`, signed URL serves `video/mp4`. Brand guide gained a Beach, Please! section and was re-uploaded.

## Update — reels on the campaign calendar

- Seeder: every reel gets a fixed posting date (1 Jun 2027, then every 4 days, to 7 Jul 2027 — the festival's first day), sent on upload and fixed with `PATCH /shorts/{id}` for reels already uploaded. No backend change: `Short.date` already existed (defaulted to upload time).
- Frontend (`campaign-calendar.tsx`, `campaign-wizard.tsx`): when the campaign is saved, the calendar loads `GET /shorts/?campaign_id=` and draws each short on its local day (chip + mobile dot, counted in the aria-label). The day popover lists them; "Play" asks for the signed URL on click and plays the video inline. Step 3 pre-fills the date range from the shorts' first and last day when the user hasn't picked dates. Shorts are read-only here.
- Calendar files, notes, tasks and the step-3 range are still not persisted — that is a separate backend feature (schema decision for Razvan), not done.
- Checks: eslint and `tsc --noEmit` pass (run in the frontend container; files formatted with prettier `--single-attribute-per-line`). Browser: Beach, Please! campaign → step 3 pre-filled 2027-06-01→2027-07-07 → calendar shows reels on their days → reel 02 plays inline (720×1280, 40 s); Stardust (no shorts) renders with an empty calendar; no console errors.
- Note: the dockerised Next dev server on macOS did not pick up file edits; `docker compose restart frontend` was needed.
