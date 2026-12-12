# 2026-12-12 — T18 MVP step 2: equivalence-v1 matching engine

- Contributor: razvan
- Task: T18 (M3.3) — step 2 of the MVP end-to-end slice: deterministic matching and qualitative equivalence scoring over the seeded interest taxonomy.

## What changed and why

- `InterestsService.match_interests()` — deterministic `equivalence-v1` qualitative matching:
  - Candidates = all roles in the target country; role similarity = clamped cosine over persisted role embeddings (dimension-guarded; roles without embeddings are skipped).
  - Same-entity candidates flagged; exact target-country alias surfaced (`exact_alias`, e.g. football→`fotbal` in RO).
  - Audience and seasonality components are unavailable in P0 → reported as missing, applied weight renormalized to role only (per spec §6.2: 0.5/0.5 = 1.0), `score_mode="qualitative"`. Durability is never defaulted to 1.
  - Provisional no-match threshold 0.3; below-threshold candidates carry an explicit rejection reason; if nothing is selected, `no_match=true` and all reasons are prefixed.
  - Ranking is score-desc with stable entity-ID tie-break; responses include scoring version, embedding model, threshold, per-candidate components/weights/evidence/reason. No provider calls at match time — pure math over persisted vectors (deterministic replay verified: identical response hash on repeated calls).
- `POST /api/v1/interests/match` (authenticated, read-only). Repository gained role-by-entity/country and entity-term lookups. Frontend client regenerated.

## Files touched

- `backend/app/modules/interests/{service,repository,schemas,router}.py`
- `frontend/src/lib/api/generated/` (regenerated)

## Checks and demo results

- ruff/format/mypy/ty pass; frontend client regenerated.
- Error paths: unauthenticated 401; unknown entity `interest_not_found`; entity without a source-country role `interest_role_not_found`.
- Live matrix (RO/DE/US/FR targets):
  - football US→RO: **SAME entity + `fotbal` alias at 0.871** — clean ~0.45 gap to the next candidate (0.414).
  - Black Friday US→RO: SAME + alias at 0.873; coffee US→FR: SAME + `café` at 0.837.
  - Thanksgiving US→RO: best analog **Black Friday 0.624** then Christmas markets 0.519 — semantically the right adaptation answer (the RO retail moment is Black Friday, not a Thanksgiving analog).
  - American football US→DE: best analog soccer 0.702 — the correct cultural analog.
  - Oktoberfest DE→US: best analog Christmas markets 0.649 (festive outdoor gathering), then Thanksgiving 0.454.
- M3.3 demo acceptance ("at least three mappings or unresolved references") is satisfied by the same-entity mappings plus analog rankings with rationale.

## Quality assessment (honest)

- **Strong:** same-entity + alias matches are unambiguous (0.84–0.87, ~0.35–0.45 gap to runner-up); mid-tier analogs are semantically sensible for adaptation strategy.
- **Weak:** the noise floor is high — unrelated pairs (e.g. Martisor↔football 0.315, coffee↔Black Friday 0.433) clear the 0.3 threshold because all role texts share register/style, inflating cosine. Consequences: (1) nothing produced `no_match=true` in the test matrix — the mechanism exists but the provisional 0.3 cutoff never fires; (2) sub-0.5 candidates are mostly noise presented as "selected".
- **Recommended calibration (follow-up, not silently tuned):** raise the no-match threshold to ~0.55–0.6, or subtract a per-pair baseline (mean similarity normalization), and separate `same_entity` results from analog ranking. Requires calibration fixtures per spec §6.2 before confident recommendations.

## Limitations / follow-ups

- Evidence IDs in candidate output are empty until roles get evidence linkage (Wikipedia source records exist; curation step pending).
- `limit` truncates after ranking; all candidates above threshold count toward selection before truncation.
- Embeddings are English-text role descriptions; multilingual role text would need per-language handling.
- Dev superuser test account (`research-test-1797089709@example.com`) still promoted in the dev DB.

## Update — calibration pass (same day)

The threshold weakness above was fixed after a data-driven calibration:

- **Fixture:** full pairwise role-similarity matrix over the 20 seeded roles (125 different-entity pairs, 24 same-entity pairs, cross-country only). Distribution: same-entity 0.796–0.930; different-entity 0.292–0.702 (median 0.417), with defensible cultural analogs clustering ≥ 0.52 and noise below.
- **Change:** `NO_MATCH_THRESHOLD = 0.3` replaced by `ANALOG_SELECTION_THRESHOLD = 0.55`. Same-entity candidates are direct mappings and bypass the threshold; different-entity candidates (cultural analogs) must clear it. Added `match_kind: same_entity | analog` to the candidate schema so clients can render the two categories distinctly. Response `threshold` field now reports the calibrated analog threshold. Frontend client regenerated.
- **Re-verified matrix:** football US→RO selects only the SAME entity (0.871, `fotbal` alias) and rejects all noise; Thanksgiving US→RO selects only Black Friday (0.624) — Christmas markets (0.519) now correctly rejected as borderline; American football US→DE selects soccer (0.702); Oktoberfest DE→US selects Christmas markets (0.649); coffee US→FR selects the SAME entity (0.837, `café`); Martisor RO→DE selects Christmas markets at exactly 0.550 — borderline but defensible (both seasonal token-gifting traditions); score and reason remain visible so a reviewer can overrule.
- Checks re-run: ruff/format/mypy/ty pass; deterministic replay unchanged.
- The calibration is fixture-derived (8 entities, 4 countries, one embedding model) — recalibrate when the taxonomy grows, role texts change language, or the embedding model changes; the constant carries this note.
