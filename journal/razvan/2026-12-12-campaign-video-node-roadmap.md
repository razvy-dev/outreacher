# Campaign video node roadmap

- Contributor: razvan
- Task: User-requested plan for required and optional LangGraph nodes; no technical task ID assigned.

## What changed and why
- Added a detailed node roadmap for expanding the current campaign-generation graph into the spec's full evidence-backed video workflow.
- Separated the P0 pipeline from optional experiments, included node responsibilities/contracts, proposed graph flow, experiment scorecard, implementation order and quality bar.
- Explicitly excluded custom model training/fine-tuning.

## Files touched
- `docs/plans/razvan/campaign-video-quality-node-roadmap.md`
- `journal/razvan/2026-12-12-campaign-video-node-roadmap.md`

## Architectural decisions
- Kept Taskiq responsible for durable jobs and LangGraph for typed stage orchestration. Human approval remains an external durable gate; model nodes cannot approve.
- Optional provider/media experiments must retain the baseline render and pass the same QA/review gates before promotion.

## Checks
- Compared node coverage against the product spec's M1/M2/M3/M4/M5/M8/M9/M10/V1–V5 requirements and the technical spec's campaign lifecycle, creative contracts, and T30–T35/T38/T43/T44 tasks.
- `git diff --check` passed.
- No code/runtime checks were needed for this planning document.

## Limitations and follow-up
- This is a roadmap, not an implementation or a commitment that every optional experiment will be adopted. Provider and platform capabilities/terms should be verified before an experiment is selected.
