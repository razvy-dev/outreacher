# 2026-12-12 — Pipeline test campaigns (razvan)

Seed script: `backend/scripts/seed_pipeline_test_campaigns.py` (idempotent, by campaign name; in-process services, no `/start`, no outbox, no workflow rows; Taskiq broker not started so transcription enqueue is skipped, transcript = NULL).
Run: `docker compose exec -T backend sh -c 'cd /app && uv run python -m scripts.seed_pipeline_test_campaigns'`

Org: NIBIRU (f1272b44-453f-4782-b3dc-418c8f777f6d), user demo.nibiru@example.com, product "Beach, Please! 2027" (b46a6199-b2f1-4e41-a303-7fa9e40d52eb). Objective: ticket_sales.

Note: `CampaignInternationalizationService.create` makes a CHILD campaign (same name, `source_campaign_id` = source) that carries the target countries. Shorts and the input version live on the SOURCE campaign.

## 1. English (GB / stan1293) -> RO, BG, DE
- Source campaign: 656a1ee3-777e-493f-85a2-f3c5fb9fbf86 "Beach, Please! 2027 — International Early Bird"
- Internationalization (child) campaign: f576b886-7d9a-444c-aa54-c89a1c8ff5ce
- Shorts: 6a405fdf-bb60-4209-bf09-dcaf016fdd7d "Reel 01" (beachplease_01, asset de39f0cd-95b2-4686-b4a9-524de581828d, 8406672 B); 7140bb42-80cf-4be7-9d5a-4e0d9d71d619 "Reel 02" (beachplease_02, asset ef6a1895-d182-4324-a126-6eda09a28fbd, 9777285 B)

Copy:
```
Beach, Please! is back at NIBIRU, 7–11 July 2027: five days of hip-hop on the Black Sea shore in Costinești, Romania. The line-up will be announced soon, and discounted tickets are already on beach-please.ro, from 189 EUR. #BeachPlease

Ages 14+. Line-up subject to change.
```

## 2. Romanian (RO / roma1327) -> US, GB
- Source campaign: 43ae48b6-09ae-4436-845e-88c744a04267 "Beach, Please! 2027 — lansare SUA"
- Internationalization (child) campaign: 7d16fafd-8970-4ef3-a381-da13a7248d8a
- Shorts: 39959483-2b96-42a5-bc2f-4a67247f7f0a "Reel 06" (beachplease_06, asset b5916c0d-7899-467e-ae27-f526ac2aa7e6, 5832921 B); 2b0917c5-ddc3-41e8-910f-1d0f595c1867 "Reel 09" (beachplease_09, asset 20b3f22e-d8a4-48ea-adb7-776b49184b2a, 7229371 B)

Copy:
```
Beach, Please! se întoarce la NIBIRU, 7–11 iulie 2027: cinci zile de hip-hop pe malul Mării Negre, la Costinești, România. Line-up-ul se anunță în curând, iar biletele cu reducere sunt deja pe beach-please.ro, de la 189 EUR. #BeachPlease

Acces de la 14 ani. Line-up-ul poate suferi modificări.
```

## Verification
- Counts before -> after: campaign 10 -> 14 (2 source + 2 child), short 20 -> 24, asset 44 -> 48, campaign_target_country 0 -> 5; campaign_country_generation / campaign_short_generation / campaign_workflow_run / campaign_workflow_outbox all 0 -> 0.
- All 4 assets: kind video, video/mp4, processing_status ready, checksum set. S3 download of two assets matched size and sha256.
- Re-run is a no-op (everything reported as existing).
- Reels chosen: vertical 720x1280 with audio (~-15 to -16 dB mean), 26-42 s.
