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
