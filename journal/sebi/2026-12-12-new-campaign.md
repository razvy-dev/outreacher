# 2026-12-12 — New campaign (frontend only)

- Contributor: sebi
- Task: no task ID; requested directly by sebi.

## What changed
- Sidebar: "New campaign" link (megaphone icon) to `/dashboard/campaigns/new`.
- Step 1: form with name, start date and end date (existing `DateInput` calendar popups; end date cannot precede start). Validation focuses the first invalid field.
- Step 2 (after "Create campaign"): `CampaignCalendar` with one large calendar per month (max 24), every day from start to end highlighted, edge days stronger. Clicking a day opens a popover with 4 buttons: Files, Notes, Tasks, Close. Files lists the day's files and adds/removes them; Notes and Tasks are simple lists. Days with items show a count badge. "Edit details" goes back to step 1 keeping the values.
- Fixed submit buttons sitting flush under the last field in the campaign, organization and ICP forms (`m-0` on the fieldset cancelled `space-y`; forms now use `flex flex-col gap`).

## Files touched
- frontend/src/components/campaigns/{campaign-form,campaign-calendar}.tsx (new)
- frontend/src/app/(protected)/dashboard/campaigns/new/page.tsx (new)
- frontend/src/components/dashboard/sidebar.tsx, setup/organization-form.tsx, setup/icp-form.tsx

## Architectural decisions
- None raised. There is no campaign backend, so nothing is persisted: files, notes and tasks live in component state and are lost on reload.

## Checks
- `tsc --noEmit`, `eslint src` clean. Browser: validation, two date popups, step 2 calendar (11 days for 10–20 Dec), day menu with 2 files, a task and a note, count badge, gap above the submit button (20px).

## Limitations / follow-ups
- Needs a campaign module (model, endpoints, file upload) to persist anything.
- Day cells are 48px (56px from `sm`); not re-checked on tablet widths.

## Follow-up: calendar redesign
- `campaign-calendar.tsx` no longer looks like the date picker: no `ui-calendar-*` classes (those stay untouched for the `DateInput` popups). It is a planner-style month view: one month at full width, Monday-first gapless bordered grid padded to whole weeks, weekday header, today marked with a filled number.
- Day boxes are much bigger (about 128×144 px at 1280 wide; `min-h-24` / `sm:min-h-28` / `lg:min-h-36`). In-range days are glass cells with a brand accent bar, start/end carry a "Start"/"End" pill, out-of-range days are dimmed and not clickable. Items show as file / note / task count chips (dots on mobile, 42×96 px cells at 375 px).
- Several months: a pager (previous/next, "1 / 2") limited to the campaign's months (max 24). Replaces the old side-by-side months.
- Day menu (Files / Notes / Tasks / Close) unchanged. Checked in the browser at 1280×860 and 375×812: add 2 files, a task and a note (cell shows 4 items), pager disables at the last month, days after the end date are not buttons, Edit details keeps the values.
- Not checked: tablet widths.
