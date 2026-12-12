# 2026-12-12 — Play uploaded campaign shorts in calendar

- Contributor: alex.
- Task ID: UI fix requested during Railway short upload troubleshooting; no Alex task ID assigned.
- Changed `campaign-calendar.tsx` to render the existing asset URL based video preview for source `ShortPublic` entries as well as localized shorts. This exposes native playback controls for uploaded shorts.
- Files touched: `frontend/src/components/campaigns/campaign-calendar.tsx`; this journal entry.
- Architectural decisions: none; reuses existing assets URL endpoint and preview component.
- Checks: not run. User requested implementation, not verification.
- Limitations/follow-up: deploy the frontend for the Railway UI to show the change. Playback depends on the asset URL endpoint returning a valid signed URL.
