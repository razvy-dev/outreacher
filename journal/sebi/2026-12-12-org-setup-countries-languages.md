# Organization setup: countries and languages pickers

- Contributor: sebi
- Task: Route all country/language API interaction through `useOrganizationSetup` and add the pickers to the organization setup form.
- Changes: `useOrganizationSetup` now takes `resource` (`industries` default, `countries`, `languages`) and returns normalized `options` (`{code, label}`) instead of `industries`. Countries use `alpha2_code`/`name`; languages use `glottocode`/`name`. Added generic `SetupMultiSelect` (the former industry picker logic) with thin `IndustryMultiSelect`, `CountryMultiSelect` and `LanguageMultiSelect` wrappers. `setup/organization/page.tsx` has new Countries and Languages fields (hidden inputs `countries`, `languages`).
- Files touched: `frontend/src/hooks/use-organization-setup.ts`; `frontend/src/components/inputs/{setup,industry,country,language}-multi-select.tsx`; `frontend/src/app/setup/organization/page.tsx`.
- Architectural decisions: none raised. The hook calls all six queries and enables only the active resource, to respect the rules of hooks. Pickers are multi-select for both resources; change to single-select for country if the org model needs one.
- Checks: `tsc --noEmit` and ESLint on touched folders pass (run in the frontend container). Manually checked in the browser: country search "rom" returns Romania and selects it; language search "romanian" returns results.
- Limitations: the form still submits nowhere. Search ranking is plain substring (`ilike`), so "ron" matches names that merely contain it.

## Fix: "Unable to load countries" on empty search
- Cause: list routes are `/api/v1/<resource>/` (trailing slash). Next stripped the slash (308), FastAPI redirected back (307) to its own host, which the browser blocked. Search routes have no slash, so they worked. Affected industries, countries and languages lists.
- Change: `frontend/next.config.ts` sets `skipTrailingSlashRedirect: true` and adds a rewrite `/api/v1/:path*/` that keeps the slash. Config-level change, flagged for Razvan.
- Note: browsers that already cached the old 308 need a hard reload / cleared cache.

## Fix: picker popover opened upward
- `PickerPopover` measured once on open (while content was still loading) and flipped above the trigger whenever the full list did not fit below. Now it always opens below, caps height to the available space (max 450px) with internal scroll, re-measures through a `ResizeObserver` as options load, and flips up only when less than 160px is available below. `.ui-picker-popover > .ui-menu` inherits max-height (`globals.css`).
- Shared component: also affects `CustomSelect` and calendar/time pickers (positioning only). Checked industries/countries/languages at 1280x800; tsc and ESLint pass. Not re-checked on the other pickers.
