# Chat UI redesign inside dashboard shell — razvan

Ad-hoc frontend task requested directly by Razvan (no spec task ID). Contributor: razvan.

## What changed and why

The organization knowledge chat (`/dashboard/chat`) previously rendered its own
full-viewport `material-canvas` page with a duplicate header, atmosphere layers,
and a "Back to dashboard" link — even though it lives under `dashboard/layout.tsx`
which already provides `DashboardShell` (sidebar + top bar). It was also missing
from the sidebar navigation entirely.

- `components/dashboard/sidebar.tsx` — added a "Chat" `NavLink` (MessageSquareText
  icon) between Influencers and Settings; active on `/dashboard/chat*`.
- `components/dashboard/dashboard-shell.tsx` — converted to a client component
  (`usePathname`) so the chat route can get a bounded `h-dvh` row instead of
  `min-h-dvh`. All other routes keep the growing-page behavior. `main` is now
  `flex min-h-0 flex-1 flex-col` so pages can opt into filling the remaining
  viewport height; existing pages are unaffected (verified).
- `components/chat/chat-workspace.tsx` — removed the nested canvas/atmosphere/
  duplicate header/back link. Now renders the standard page header pattern used by
  Influencers (icon tile + title + org subtitle) and a two-pane layout: left rail
  with `KnowledgeStatusCard` + `ChatThreadList`, right `material-glass-featured`
  conversation panel. Mobile keeps the "Threads & index" toggle; the rail scrolls
  inside the grid (`max-h-[70dvh] overflow-y-auto`) instead of pushing the page.
- `components/chat/chat-message-list.tsx` — empty state gets `overflow-y-auto`.
- `app/(protected)/dashboard/page.tsx` — button label "Organization RAG chat" →
  "Organization chat".

## Files touched

- `frontend/src/components/dashboard/sidebar.tsx`
- `frontend/src/components/dashboard/dashboard-shell.tsx`
- `frontend/src/components/chat/chat-workspace.tsx`
- `frontend/src/components/chat/chat-message-list.tsx`
- `frontend/src/app/(protected)/dashboard/page.tsx`

## Architectural decisions raised to Razvan

- `DashboardShell` is now a client component and branches on `pathname` for the
  chat route (`h-dvh` vs `min-h-dvh`). Chosen over viewport-height `calc()` hacks
  so the chat's internal scroll regions are genuinely bounded. Flagging since it
  adds route-awareness to the shared shell; alternative would be a nested layout
  escape hatch, which App Router does not provide cleanly.
- No backend/schema/API changes.

## Environment repair (needed for verification)

Local dev DB `alembic_version` was stamped `06109284f5a5`, a merge revision that
only existed as an uncommitted local file (stale `.pyc` showed parents
`110ddd116f0f` + `b8e3f1a9c472`) and was later regenerated as different committed
revisions — `alembic upgrade head` failed and the backend container exited. Fixed
by: setting `alembic_version` to `110ddd116f0f`, `alembic upgrade a8f4c2d9e1b0`
(applied `1ed0daa19ca4` + campaign migration), `alembic stamp 81eaf5fd8c15`, then
`alembic upgrade head` (chat, shorts, merge revisions applied). Worth noting for
other contributors: anyone with a DB stamped by that old local merge revision will
hit the same failure.

## Checks run

- `tsc --noEmit` and `eslint` on touched areas: clean.
- Playwright (desktop 1280x720): logged in, sidebar shows Chat, sent a starter
  prompt — thread created, assistant reply with MCP citation rendered, thread
  list updated, "Knowledge index auto-synced" notice shown. `scrollHeight ==
  innerHeight` (no page scroll); message area scrolls internally.
- Playwright (mobile 390x844): rail hidden by default, "Threads & index" toggle
  opens it inside the bounded grid; no page scroll in either state.
- Regression: `/dashboard`, `/dashboard/creators`, `/dashboard/settings` render
  normally; settings still page-scrolls as before.
- Screenshots: `output/playwright/chat-desktop.png`, `chat-mobile.png`,
  `chat-mobile-rail.png`.

## Limitations / follow-ups

- Verified via DOM metrics and snapshots; screenshots saved for visual review.
- Starter prompts are in Romanian — left as-is (matches org language); flag if
  they should be localized.
- Rename/delete thread flows unchanged; only exercised delete-button presence,
  not an actual delete.

## Declutter pass (same day, follow-up request)

Razvan asked to reduce clutter: "take out the knowledge rag sync and the header
and leave the conversation empty without the stuff in it."

- `chat-workspace.tsx` — removed the page `<header>` (icon tile, "Chat" title,
  org subtitle). The mobile "Threads & index" toggle moved into the conversation
  title bar as an icon-only ghost button (`lg:hidden`) so mobile keeps access to
  the thread rail. Removed `KnowledgeStatusCard` from the sidebar rail along with
  `useOrganizationKnowledgeStatus`, `useRefreshOrganizationKnowledge`,
  `handleManualRefresh`, the auto-refresh toggle state, the "Knowledge index
  auto-synced" notice chip, and the `knowledge_refreshed` handling. The send
  payload now hardcodes `auto_refresh_knowledge: true` (the previous default;
  the toggle UI is gone). The thread title/rename bar inside the conversation
  panel was kept (Razvan confirmed "page header only").
- `chat-message-list.tsx` — empty state reduced to a single centered line
  ("Ask anything about your organization."); removed the hero, the four
  starter-prompt cards, `STARTER_PROMPTS`, and the now-unused
  `organizationName`/`onSelectStarterPrompt` props.
- `knowledge-status-card.tsx` and the two knowledge hooks in `use-chat.ts` are
  now unused by the UI but left in place (no other callers; can be removed in a
  later cleanup if the RAG sync UI is dropped for good).

Checks: `tsc --noEmit` + `eslint src/components/chat/` clean. Playwright:
`/dashboard/chat` shows no page header and no knowledge card; "New chat" shows
only the placeholder line above the composer; existing thread messages,
citations, rename, and mobile toggle still work. Test thread created for the
empty-state check was deleted afterwards.
