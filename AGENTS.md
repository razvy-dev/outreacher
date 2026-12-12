# Contributor Agent Instructions

These instructions apply to every coding agent working in this repository.

## Contributor identity

Before doing any implementation work, set the contributor identity for the task:

```text
CONTRIBUTOR_NAME: sebi | alex | razvan
```

Use the name assigned by the task owner. If no name is assigned, stop and ask for one. The identity determines which contributor task file is authoritative:

- `docs/spec/sebi-tasks.md`
- `docs/spec/alex-tasks.md`
- `docs/spec/razvan-tasks.md`

An agent must not implement another contributor's task. Small changes required to unblock the assigned task are allowed only when documented in the journal and raised to Razvan when they affect architecture or ownership.

## Required startup procedure

Before implementing anything, do all of the following:

1. Read the relevant product and technical specifications in `docs/spec/`.
2. Read the contributor task file for `CONTRIBUTOR_NAME` and identify the exact task being worked on.
3. Run `git fetch origin` to refresh the view of remote branches.
4. Inspect the current branch, working tree, and relevant remote branches with read-only Git commands.
5. Read recent entries in `journal/` and especially `journal/{other-contributor}/` to learn whether another contributor has already implemented or is implementing something useful for this feature.
6. Confirm that the task is not already assigned to or being implemented by another contributor. If ownership is unclear, stop and clarify before editing.

Do not skip the documentation or journal review because a task appears small.

## Git and safety rules

- Do not use destructive actions: no `git reset --hard`, `git checkout` to discard work, forced updates, deleting branches, deleting untracked work, or broad filesystem deletion.
- Keep Git read-only during implementation. Do not commit, amend, rebase, merge, cherry-pick, push, or change branches. The only required Git state-changing operation is the startup `git fetch origin`.
- Preserve existing user and contributor changes. Never overwrite unrelated edits.
- Use normal file edits only within the assigned task scope.
- If a potentially destructive action appears necessary, stop and raise it to Razvan instead of taking it.

## Validation and tests

Do not write automated tests for implementation tasks. Use existing checks and manual verification. Use Playwright when browser or UI behavior needs to be exercised. Record what was checked and any limitations in the journal entry.

## LangGraph campaign nodes

These rules apply to work under `backend/app/infrastructure/workflows/` and the campaign generation roadmap in `docs/plans/razvan/campaign-video-quality-node-roadmap.md`.

- Read the campaign video roadmap, relevant product/technical requirements, assigned contributor task file, current workflow code and recent journals before implementing a node. Keep node ownership with the assigned contributor.
- Put each node in its own module. A node is a thin orchestration function: validate/read its typed state, call domain/provider services, persist its result through the persistence service, and return small typed state updates. Keep business rules, database queries, provider protocols, media execution and deterministic algorithms out of node bodies.
- If a new AI capability or deterministic infrastructure is needed, extract it as a separately named service/adapter with a typed contract, bounded inputs/timeouts/resource use, explicit errors, and its own provider/configuration/version metadata. Nodes call the service; they do not embed provider SDK logic, FFmpeg commands, query logic, or reusable algorithms. Coordinate new cross-module contracts with Razvan before implementation.
- Persist every validated AI-generated output and every node attempt/result in PostgreSQL before a dependent node consumes it. Include organization/run/country scope, input and output artifact IDs/hashes, schema and prompt versions, model/provider/service versions, status/attempt/timing, evidence/source IDs, warnings and safe error metadata. Store media bytes only in private asset storage and reference them by owned asset ID/checksum. Never store secrets, hidden chain-of-thought, or the only copy of a result in graph state/logs. Human approvals are separate authorized records bound to an exact artifact hash; nodes and model credentials cannot create approvals.
- Graph state carries typed, compact values and artifact IDs needed for execution. It is not the audit history. Reuse an existing successful artifact only when its input hash and relevant implementation/config/prompt versions match. Preserve failed attempts and partial outputs.
- Keep contributor branches independent: implement node modules, service interfaces, schemas and persistence, but do not import/register nodes in or otherwise edit the shared `graph.py`. Razvan performs graph composition, fan-out/join wiring, gates, reducers and compile/runtime validation after contributor branches merge. Do not create a second graph or independently wire a partial graph.
- Keep Taskiq responsible for durable jobs, leases, retries, cancellation and cross-child-campaign work. Use LangGraph for within-run node flow. Parallelize only independent branches with bounded concurrency and explicit joins; never skip dependencies or human approval gates. A child-country failure must not cancel sibling countries.
- Store prompts as immutable, versioned Markdown files under `backend/app/infrastructure/ai/prompts/<workflow>/<node>/v<major>.<minor>.md`. Each file must include a stable prompt ID/version, purpose, required inputs/context, output schema, constraints and change note. Load prompts through a prompt service; do not inline evolving long-form prompts in nodes/services. Persist the exact prompt ID/version (and content hash) with each AI artifact. Any prompt edit creates a new versioned file; never silently rewrite an old version. Keep secrets and tenant data out of prompt files.
- Prefer named model configurations and deterministic settings in code/config, not prompt prose. Prompt changes must be reviewable in diffs and compared using the same fixtures before promotion.

## Fast campaign-generation evaluation

Every contributor must make their node easy to inspect with a repeatable, short run that produces real, saved output. Use a sanitized, version-controlled fixture for stable inputs and a configured real provider for the “real output” run; never commit customer data, credentials, generated private assets, or provider responses containing personal data.

- Provide a small script under `backend/scripts/` that runs one selected node or a bounded local graph slice against a named fixture and organization. It must support `--dry-run`/fake-service mode for fast contract checks and `--live` for actual configured provider/service calls. Live mode must require explicit fixture/organization selection and respect normal tenant, budget, rights and concurrency checks.
- Print a concise run ID and node-by-node status, prompt/model/service versions, elapsed time, token/cost metadata when available, artifact IDs, output preview or private asset link, QA findings and errors. Keep full validated output in PostgreSQL; do not dump secrets or unrestricted source content to logs.
- Save a baseline artifact set and make comparison a first-class mode: run the current prompt/config and a candidate prompt/config on the same fixture, then show structured field diffs, schema/constraint failures, evidence coverage, deterministic QA deltas, media metrics, latency/cost, and a human rating form or recorded rating. Do not claim improvement from one model score or predicted ad performance. Keep baseline and candidate outputs separately versioned.
- For video changes, the fast path must produce a playable MP4 where the fixture and providers permit it, then run full decode, audio/video timing, caption/layout checks and representative-frame review. A text/storyboard result is not a successful video smoke run. If live provider/media prerequisites are unavailable, report the exact blocked stage and still run the dry-run contract path.
- Record command, fixture/version, provider/prompt versions, outputs/artifact IDs, checks and limitations in the contributor journal. No custom model training or fine-tuning is in scope.

## Architecture decisions

Flag every architectural decision, including changes to schemas, module boundaries, persistence, workflows, MCP interfaces, provider contracts, security boundaries, file storage, rendering, or deployment. Raise the decision to Razvan before implementing it when it could affect another contributor or an existing contract. Do not silently introduce a new pattern.

## Completion journal

When done, write a journal entry in `journal/{CONTRIBUTOR_NAME}/`. Use a new Markdown file named with the date and task, for example:

```text
journal/sebi/2026-12-09-m11-onboarding.md
```

The entry must include:

- contributor name and task ID;
- what changed and why;
- files touched;
- architectural decisions raised to Razvan and their resolution/status;
- checks or Playwright flows run and their results;
- known limitations, follow-up work, and handoffs for other contributors.

Create the contributor journal directory if it does not exist. Keep entries factual and concise so other branches can use them during their startup review.
