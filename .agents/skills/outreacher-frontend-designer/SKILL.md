---
name: outreacher-frontend-designer
description: Design and implement original Outreacher frontend experiences in Next.js from the project's visual direction and bundled inspiration. Use for new screens, substantial UI redesigns, dashboard layouts, responsive interaction work, and reusable frontend components. Do not use for backend-only work or tiny copy-only edits.
---

# Outreacher Frontend Designer

Create original, production-ready designs for Outreacher. Treat the bundled images as a visual direction, not layouts to reproduce. Adapt the direction to the product's outreach workflows, actual content, and user goals.

Before designing or editing, read [references/design-direction.md](references/design-direction.md) and inspect the relevant images it identifies. Also read `frontend/AGENTS.md` and the repository's `nextjs` and `vercel-react-best-practices` skills before implementation.

## Start with an inventory

Before proposing or creating the design:

1. Inventory the relevant routes, layouts, feature components, shared UI, hooks, generated API operations, styles, icons, and assets already in `frontend/`.
2. Identify what can be reused, what needs extension, and what is genuinely missing.
3. Check nearby screens so the new work belongs to the same product.
4. Briefly state the reuse plan before making substantial changes.

Do not create a replacement component when an existing component can be extended cleanly. Do not force reuse when it would produce misleading semantics or an awkward API.

## Design and architecture

- Generate a custom composition for the requested workflow. Do not trace, clone, or mechanically transplant any inspiration screen.
- Favor modular design: compose screens from focused feature components and reusable shared primitives. Keep route files thin.
- Put feature-specific UI, hooks, validation, and behavior under the owning `features/<feature>/` area. Put broadly reusable primitives and infrastructure under `shared/`.
- Keep server/client boundaries narrow. Add `"use client"` only where interactivity requires it.
- Prefer calling an existing project hook or a focused custom hook over issuing fetches, calling the generated SDK, or embedding stateful orchestration directly in visual components.
- Use generated TanStack Query operations through feature-owned hooks. Keep generated files untouched.
- Use React Hook Form for every form on the website, including short forms. Add schema validation through the project's existing resolver/Zod setup when validation is required.
- Design responsive states deliberately rather than shrinking a desktop dashboard. Preserve hierarchy and primary actions on narrow screens.
- Include loading, empty, error, disabled, focus, hover, and success states where the workflow can reach them.
- Preserve semantic HTML, keyboard access, visible focus, useful labels, and sufficient contrast. Atmosphere must not compromise legibility.

## Execution

Use the real product data shape and terminology. Separate data/interaction logic from presentational composition, but avoid abstractions that have only speculative future value.

When visual judgment is material, inspect the result in a real browser at representative desktop and mobile sizes. Compare it to the design direction for hierarchy, density, depth, restraint, and responsiveness—not for pixel similarity.

Run the relevant frontend TypeScript, lint, and build checks before handoff. Report any environment-only build limitation separately from code failures.
