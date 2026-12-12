# Proposal for Razvan: link each font entry to its asset

- Contributor: sebi
- Task: T07 (brand), contract gap found during T06 brand step
- Status: IMPLEMENTED PROVISIONALLY (user asked to go ahead), pending Razvan's review of the `Brand.fonts` contract.

## Problem
`beach-please-onboarding.md` L100 defines `fonts[]` as `{nume, asset_id, license_ok}`. Today `Brand.fonts` is `list[dict]` with `name` / `license_ok` only. Font files are uploaded as a separate `font_files` list and stored as `font_asset_ids`. Nothing links a font entry to its file, so the compiler/QA ("available fonts", "missing assets/fonts", T07 warning on unsupported fonts) cannot tell which file belongs to which font name.

## Proposal (smallest change)
1. Each font entry gets an optional `asset_id` (string UUID), still inside the existing free-form `fonts` JSON, so no migration.
2. Create: the frontend sends font rows in the same order as `font_files`; rows that have a file carry `file_index`. The service uploads the files, then replaces `file_index` with `asset_id` before saving. `font_asset_ids` stays as the flat list for deletion and cleanup.
3. Update: removing a font via `remove_font_asset_ids` also drops the entry whose `asset_id` matches. Adding a file adds an entry with its `asset_id`.
4. Validation: an `asset_id` in `fonts` must be in `font_asset_ids`, otherwise 422 `invalid_brand_asset`. A font without `asset_id` is allowed (name only) and shown as a warning, as the spec says.
5. Frontend: each font row gets its own file input instead of one shared picker.

## Alternative
Keep the flat lists and pair by position. Rejected: removals shift positions and break the pairing.

## Questions for Razvan
- OK to keep `fonts` free-form and add `asset_id` (and `license_ok` stays), or do you want a typed schema? The spec also uses `nume`; the frontend uses `name`. Which key is final?
- Should the compiler read `asset_id` from `Brand.fonts` or resolve through `font_asset_ids`?

## Implemented
- `backend/app/modules/brand/service.py`: `_validate_font_entries` runs before any upload (create and update). `file_index` must be an int in range and not repeated; `asset_id` and `file_index` are mutually exclusive; on create no `asset_id` is accepted; on update an `asset_id` must be in `brand.font_asset_ids` minus the ids being removed. Otherwise 422 `invalid_brand_asset`. `_link_font_entries` swaps `file_index` for `str(asset.id)` after upload (never stored). A PATCH that only sends `remove_font_asset_ids` strips the matching `asset_id` from the stored entries. `schemas.py` unchanged (fonts stay free-form), so no migration and no client regeneration.
- `frontend/src/components/setup/brand-form.tsx`: each font row has its own file input and shows its saved or new file. The shared "Font files" picker is gone. Saved font files that no entry points at (older brands) are listed under Fonts so they can still be removed. Deleting a row or replacing its file adds the old id to `remove_font_asset_ids`. Shared by setup and settings, so both are covered.

## Files touched
`backend/app/modules/brand/service.py`, `frontend/src/components/setup/brand-form.tsx`, this journal entry.

## Checks
- ruff format/check and mypy on `app/modules/brand` pass (backend container); `tsc --noEmit` and eslint on setup, settings, hooks pass (frontend container).
- API on "Acme Test Inc.": POST with out-of-range index, repeated index, foreign `asset_id` and both keys each gave 422; one linked plus one name-only font gave 201 with `asset_id` on the first only. PATCH with an unknown `asset_id` gave 422. The validator rejects a non-string `asset_id` (hardened after review, so `[]` is a 422, not a 500).
- No upload happens before validation: after the 422 requests the org had exactly the 2 font assets from the successful calls.
- Real form flow in Settings > Brand (file set through `DataTransfer`): attach a file to font A and save (A gets `asset_id`, `font_asset_ids` holds only it, reload shows "Saved"); attach a different file to A and save (new id replaces the old one); delete row A and save (`fonts` is `[B]`, `font_asset_ids` empty). Both submit paths (setup and settings) pass `fontFiles` through.

## Known limitations
- Replaced or removed font files are dropped from the brand but their `asset` rows stay in the DB (asset cleanup is T10). Test data left for "Acme Test Inc." (brand `ba9a10f8-...`): one font entry (B) and 4 orphan font assets.
- The remove button wraps to its own line in the font row (cosmetic).
- The "missing font file" warning from T07 is not implemented yet; the row only shows an optional hint.
- Still open for Razvan: `name` vs `nume`, and whether the compiler reads the link from `Brand.fonts[].asset_id` or resolves through `font_asset_ids`.
