# Demo accounts: Bible Chat and NIBIRU (new seeders)

- **Contributor:** sebi (via Claude)
- **Task:** demo/judging preparation. Two accounts are seeded from web research, with
  embeddings and five reels each, chosen for the best expected result after our
  localization run. The old `seed_demo_account.py` is deleted.

## What changed

- `backend/scripts/demo_seed_lib.py`: a shared stdlib HTTP client with idempotent
  steps (signup, org, profile, brand, ICPs, products, campaigns, shorts). It also
  handles the knowledge refresh, which builds the OpenAI embeddings; the
  admin-only interest-role refresh is attempted and skipped otherwise. It ends
  with search reindex and a verify step (onboarding, knowledge `ready` with
  passages, shorts `ready` with signed URLs serving `video/*`). It also contains
  the reel scorer:
  - reach (log views within the account) and engagement shrunk for small samples;
  - length fit, 15–45 s being the voiceover/caption sweet spot;
  - whether there is speech or on-screen text to localize;
  - penalties for dated offers, past-edition artists (report item #14) and
    third-party rights;
  - a campaign match bonus;
  - at most N picks per ad format.
  Facts checked by watching the clips go into each seeder's `verified` table, and
  candidates plus the selection are cached in `demo_assets/<org>/reels/selection.json`.
- `backend/scripts/seed_biblechat.py` covers thebiblechat.com (a Romanian-founded AI
  Bible app). It seeds EUR plans from the DE App Store, 4 ICPs and 2 campaigns.
  Reels come from the official YouTube Shorts channel, because TikTok and Instagram
  list nothing to anonymous clients. The picks are 5 narrated Bible stories. The
  "Get Answers" testimonial cards were rejected: Canva placeholder persona, a
  copyrighted worship song, and two variants claim the app cured a porn addiction.
- `backend/scripts/seed_nibiru.py` covers nibiru.net with corrected data: the
  operator, the 2027 prices and line-ups, RON→EUR at the ECB rate of 11.12.2026,
  and 4 ICPs, 8 products and 4 campaigns. Beach, Please! is dropped because it is
  a separate festival and is not on nibiru.net. Reels are TikTok @nibiru: the 600
  latest posts plus the Popular tab.
- New brand guides: `demo_assets/biblechat/ghid-brand-biblechat.md` and
  `demo_assets/nibiru/ghid-brand-nibiru.md`, both with sources.
- `.gitignore` now also ignores `DEMO_ACCOUNT_*.md`. Credentials live in the
  git-ignored `demo_assets/<org>/demo_account.json`.

## Checks

- Ran both seeders against local docker (`--api-url http://localhost:8000`), twice:
  - Bible Chat: 17 passages; NIBIRU: 21 passages. Embeddings are 1536-d.
  - Shorts: 5/5 `ready` for each account.
  - Onboarding is complete.
  - The second run updated records in place, with no duplicates.
- `ruff check`, `ruff format`, `mypy` pass on the three scripts. They import under
  macOS Python 3.9.

## Known limitations

- **Not run against production yet.** Production lacks the `/creators` routes; the
  seeders don't use them. Production must have `seed_markets` applied; missing market
  ids are skipped with a warning.
- Reel MP4s are git-ignored. Without the cached files, a fresh machine needs
  `yt-dlp`, plus ffmpeg for YouTube.
- On TikTok, speech can't be detected from metadata, so NIBIRU picks rely on the
  `verified` table.
