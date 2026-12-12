# Outreacher design system

This document describes the visual language currently implemented in the frontend. Use it as the source of truth when creating new screens or components. Preserve the existing palette, material language, typography, and interaction behavior unless a task explicitly changes the design direction.

## Product character

Outreacher is a focused outreach workspace. The interface should feel warm, precise, and calm under pressure. Dense work belongs on espresso-dark surfaces. Campaign orange marks identity, action, and selection. Green confirms progress. Violet separates insight from execution.

The visual mode is operational: hierarchy and scanability come first, with material detail used to make important controls feel tactile.

## Typography

- Use **Manrope** for interface text, headings, labels, and controls.
- Use **Geist Mono** only for technical identifiers, timestamps, codes, and numeric details.
- The font variables are `--font-manrope` and `--font-geist-mono`.
- Use strong weight and size changes for hierarchy. Avoid decorative uppercase labels unless they identify a compact category.
- Numeric data uses tabular numerals through `[data-numeric]`.

## Color tokens

These tokens live in `frontend/src/app/globals.css`:

| Token | Use |
| --- | --- |
| `--outreacher-canvas` | Page foundation and deepest background |
| `--outreacher-surface` | Standard controls and panels |
| `--outreacher-surface-raised` | Raised panels and grouped content |
| `--outreacher-surface-strong` | Hover surfaces and stronger control contrast |
| `--outreacher-ink` | Primary readable text |
| `--outreacher-ink-secondary` | Supporting text |
| `--outreacher-ink-muted` | Quiet metadata and helper text |
| `--outreacher-border` | Default borders and separators |
| `--outreacher-brand` | Campaign orange: action, identity, selection |
| `--outreacher-brand-strong` | Darker orange for action hover states |
| `--outreacher-brand-foreground` | Text placed on orange |
| `--outreacher-success` | Positive progress and confirmation |
| `--outreacher-info` | Insight and informational distinction |
| `--outreacher-danger` | Errors and destructive states |

Use semantic tokens instead of hard-coded colors in components. The Tailwind aliases are available as `bg-brand`, `text-ink`, `text-ink-secondary`, `text-ink-muted`, `text-success`, `text-info`, `text-danger`, and related names from `@theme`.

## Liquid-glass materials

The page uses one continuous warm refraction field behind translucent surfaces. Use the existing utility classes instead of inventing new glass treatments:

- `material-canvas` establishes the dark page scene and color scheme.
- `material-atmosphere` supplies the soft orange and warm light sources.
- `material-refraction-field` provides the background refraction field.
- `material-panel` is an opaque working surface.
- `material-panel-raised` is a raised opaque surface for dense content.
- `material-glass` is a quiet translucent surface.
- `material-glass-featured` is the stronger glass surface for focal content and controls.
- `material-signal-wash` is a restrained orange signal wash.

Glass uses the shared `--material-glass-*` backgrounds and shadows, `--material-blur`, and the existing border tokens. Do not add arbitrary blur, glow, or gradients to individual components when a material utility already expresses the relationship.

## Buttons

The reusable button is `frontend/src/components/buttons/button.tsx`.

```tsx
<Button>Start outreach</Button>
<Button variant="secondary">Save as draft</Button>
<Button variant="ghost">View activity</Button>
```

- **Primary** is the strongest action. It uses a warm orange gradient, restrained elevation, and a short lift on hover.
- **Secondary** is a supporting action. It uses the liquid-glass background, blur, refraction, and orange edge treatment.
- **Ghost** is a low-noise text action. It uses an animated orange underline and no fill.

All buttons have pointer cursors, visible keyboard focus, a pressed state, and a disabled state. Keep labels action-oriented and short. Do not use the reflective sweep on primary or ghost buttons; that reflection belongs only to the liquid-glass secondary treatment.

## Inputs and menus

Input components live in `frontend/src/components/inputs`:

- `Input`, `Textarea`, and `Select` provide native semantics with the shared `ui-input` treatment.
- `Field` and `Group` provide labels and grouping.
- `DateInput`, `DateTimeInput`, `MonthInput`, and `TimeInput` provide picker controls.
- `CustomSelect` provides the animated menu treatment.
- `PickerPopover` and `AnimatedPopover` provide the shared reveal behavior.

Inputs use a 44px minimum height, 10px radius, dark color scheme, orange focus ring, muted placeholder text, and danger borders for invalid state. Preserve native semantics and keyboard behavior.

Menus and pickers use a short opacity and translate/scale reveal. Exit faster than entrance where possible. Respect `prefers-reduced-motion: reduce` by removing transforms and transitions while keeping the state change visible.

## Motion

Motion is functional and local:

- Use short ease-out transitions for routine control feedback.
- Use a subtle upward lift for primary and secondary button hover.
- Use a 320ms transition for secondary liquid-glass hover changes.
- Keep the ghost underline quick and quiet.
- Use opacity and small transforms for popover entrance and exit.
- Never make motion required to understand content or complete an action.
- Always provide a reduced-motion path.

## Layout and surfaces

Use Tailwind utilities for layout and spacing. Current screens favor:

- `max-w-6xl` page content containers.
- `px-5 sm:px-8 lg:px-12` page gutters.
- `rounded-2xl` for panels and `rounded-xl` or smaller radii for controls.
- `gap-6` between major panels and `gap-4` for control groups.
- Responsive grids that collapse to one column on narrow screens.

Avoid nested cards, excessive pills, decorative grid backgrounds, and one-sided accent bars. Use full borders, a tint, or a clear text hierarchy instead.

## Accessibility baseline

Every interactive control needs a real accessible name, a visible `:focus-visible` state, and a disabled treatment where relevant. Do not replace native form semantics with visual-only controls. Keep contrast readable on dark surfaces and preserve reduced-motion behavior.

## Component locations

- Buttons: `frontend/src/components/buttons`
- Inputs and pickers: `frontend/src/components/inputs`
- UI showcase-only specimens: `frontend/src/components/ui`
- Global tokens and utilities: `frontend/src/app/globals.css`
- Design-system showcase: `frontend/src/app/ui/page.tsx`
