import type { Metadata } from "next";

import { Button } from "@/components/buttons/button";
import { InputSpecimens } from "@/components/showcase/input-specimens";
import { PaletteSwatch } from "@/components/showcase/palette-swatch";
import { TypeSpecimen } from "@/components/showcase/type-specimen";

export const metadata: Metadata = {
  title: "Design system · Outreacher UI",
  description:
    "Outreacher typography, color palette, and native input controls.",
};

const headingSpecimens = [
  {
    label: "Display",
    meta: "Manrope 700 · 64/64",
    className:
      "max-w-4xl text-5xl font-bold leading-[0.98] tracking-[-0.04em] text-ink sm:text-6xl lg:text-7xl",
    sample: "Turn more conversations into momentum.",
  },
  {
    label: "Page title · H1",
    meta: "Manrope 700 · 40/44",
    className:
      "text-4xl font-bold leading-[1.1] tracking-[-0.035em] text-ink sm:text-5xl",
    sample: "Campaign overview",
  },
  {
    label: "Section · H2",
    meta: "Manrope 600 · 28/34",
    className:
      "text-2xl font-semibold leading-tight tracking-[-0.025em] text-ink sm:text-3xl",
    sample: "Outreach performance",
  },
  {
    label: "Card · H3",
    meta: "Manrope 600 · 20/26",
    className:
      "text-xl font-semibold leading-snug tracking-[-0.015em] text-ink",
    sample: "Conversations needing attention",
  },
  {
    label: "Subsection · H4",
    meta: "Manrope 600 · 16/22",
    className: "text-base font-semibold leading-snug text-ink",
    sample: "Most active sequences",
  },
  {
    label: "Control · H5",
    meta: "Manrope 500 · 14/20",
    className: "text-sm font-medium leading-5 text-ink-secondary",
    sample: "Assigned to my team",
  },
  {
    label: "Eyebrow · H6",
    meta: "Manrope 600 · 12/16",
    className:
      "text-xs font-semibold uppercase leading-4 tracking-[0.14em] text-brand",
    sample: "Campaign health",
  },
] as const;

const palette = [
  {
    label: "Ember canvas",
    role: "Page foundation",
    color: "var(--color-app-canvas)",
    value: "oklch(13% .024 52)",
  },
  {
    label: "Espresso surface",
    role: "Panels and grouped content",
    color: "var(--color-surface-raised)",
    value: "oklch(21.5% .034 52)",
  },
  {
    label: "Campaign orange",
    role: "Identity, action, selection",
    color: "var(--color-brand)",
    value: "oklch(77% .18 52)",
  },
  {
    label: "Growth green",
    role: "Success and positive movement",
    color: "var(--color-success)",
    value: "oklch(79% .15 151)",
  },
  {
    label: "Insight violet",
    role: "Information and data distinction",
    color: "var(--color-info)",
    value: "oklch(74% .14 292)",
  },
] as const;

export default function UiPage() {
  return (
    <main className="material-canvas relative min-h-screen overflow-hidden">
      <div
        aria-hidden="true"
        className="material-atmosphere pointer-events-none absolute inset-x-0 top-0 h-[120rem]"
      />

      <div
        aria-hidden="true"
        className="material-refraction-field pointer-events-none absolute inset-0"
      />

      <div className="relative mx-auto w-full max-w-6xl px-5 py-12 sm:px-8 sm:py-16 lg:px-12 lg:py-24">
        <header className="max-w-3xl">
          <div className="mb-8 flex items-center gap-3">
            <span className="grid size-9 place-items-center rounded-xl bg-brand text-sm font-bold text-brand-foreground">
              O
            </span>
            <span className="text-sm font-semibold tracking-[-0.01em] text-ink-secondary">
              Outreacher UI
            </span>
          </div>
          <h1 className="text-4xl font-bold tracking-[-0.04em] text-ink sm:text-6xl">
            Clear at a glance.
            <span className="block text-ink-muted">Calm under pressure.</span>
          </h1>
          <p className="mt-6 max-w-2xl text-base leading-7 text-ink-secondary sm:text-lg">
            Manrope carries the product interface with a warm, precise voice.
            Geist Mono is reserved for technical details and identifiers.
          </p>
        </header>

        <div className="relative mt-16 lg:mt-24">
          <section
            aria-labelledby="hierarchy-heading"
            className="material-glass relative rounded-2xl p-5 sm:p-8 lg:p-10"
          >
            <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
              <div>
                <h2
                  id="hierarchy-heading"
                  className="text-2xl font-semibold tracking-[-0.025em] text-ink"
                >
                  Heading hierarchy
                </h2>
              </div>
              <p className="rounded-full border border-border-subtle px-4 py-2 font-mono text-xs text-ink-muted">
                Manrope Variable
              </p>
            </div>

            <div>
              {headingSpecimens.map((specimen) => (
                <TypeSpecimen key={specimen.label} {...specimen} />
              ))}
            </div>
          </section>
        </div>

        <section
          aria-labelledby="palette-heading"
          className="mt-6 grid gap-6 lg:grid-cols-[0.72fr_1.28fr]"
        >
          <div className="material-signal-wash rounded-2xl p-6 sm:p-8">
            <h2
              id="palette-heading"
              className="max-w-sm text-3xl font-semibold tracking-[-0.03em] text-ink"
            >
              After-hours momentum
            </h2>
            <p className="mt-4 max-w-md text-sm leading-6 text-ink-secondary">
              Espresso-dark surfaces keep dense work calm. Campaign orange owns
              identity and action, green confirms progress, and violet separates
              insight from execution.
            </p>
          </div>
          <div className="material-panel-raised rounded-2xl px-6 sm:px-8">
            {palette.map((swatch) => (
              <PaletteSwatch key={swatch.label} {...swatch} />
            ))}
          </div>
        </section>

        <section className="mt-6 grid gap-6 lg:grid-cols-[1.15fr_0.85fr]">
          <article className="material-panel-raised rounded-2xl p-6 sm:p-8">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-info">
              Reading text
            </p>
            <h2 className="mt-5 text-2xl font-semibold tracking-[-0.025em]">
              A confident, useful interface voice
            </h2>
            <p className="mt-4 max-w-2xl text-base leading-7 text-ink-secondary">
              Your team reached 68 new contacts this week. Twelve conversations
              are ready for a follow-up, and three campaigns need a quick review
              before the next sequence begins.
            </p>
            <p className="mt-4 text-sm leading-6 text-ink-muted">
              Supporting copy stays compact and direct, with enough line height
              to remain comfortable inside dense working surfaces.
            </p>
          </article>

          <article className="material-glass-featured overflow-hidden rounded-2xl p-6 sm:p-8">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-brand">
              Numeric data
            </p>
            <p
              data-numeric
              className="mt-6 text-5xl font-bold tracking-[-0.04em] text-ink sm:text-6xl"
            >
              12,480
            </p>
            <div className="mt-3 flex items-center gap-3">
              <span className="rounded-full bg-brand px-2.5 py-1 text-xs font-semibold text-brand-foreground">
                +18.4%
              </span>
              <span className="text-sm text-ink-secondary">
                contacts reached
              </span>
            </div>
            <div className="mt-10 border-t border-border-subtle pt-5 font-mono text-xs leading-6 text-ink-muted">
              <p>CAM-2026-1206</p>
              <p>Updated 14:32:08 EET</p>
            </div>
          </article>
        </section>

        <section
          aria-labelledby="buttons-heading"
          className="material-glass-featured mt-6 rounded-2xl p-6 sm:p-8 lg:p-10"
        >
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-brand">
              Action language
            </p>
            <h2
              id="buttons-heading"
              className="mt-4 text-2xl font-semibold tracking-[-0.025em] text-ink sm:text-3xl"
            >
              Buttons with a little voltage
            </h2>
            <p className="mt-3 text-sm leading-6 text-ink-secondary">
              Three levels of emphasis for the moments that move a campaign
              forward: decisive, supportive, and quiet.
            </p>
          </div>
          <div className="mt-8 flex flex-wrap items-center gap-4">
            <Button>Start outreach</Button>
            <Button variant="secondary">Save as draft</Button>
            <Button variant="ghost">View activity</Button>
          </div>
          <div className="mt-8 grid gap-3 border-t border-border-subtle pt-5 text-xs text-ink-muted sm:grid-cols-3">
            <p>
              <span className="font-semibold text-ink-secondary">Primary</span>{" "}
              · forward motion
            </p>
            <p>
              <span className="font-semibold text-ink-secondary">
                Secondary
              </span>{" "}
              · useful support
            </p>
            <p>
              <span className="font-semibold text-ink-secondary">Ghost</span> ·
              low-noise escape hatch
            </p>
          </div>
        </section>

        <InputSpecimens />

        <footer className="mt-12 flex flex-wrap items-center justify-between gap-4 border-t border-border-subtle pt-6 text-xs text-ink-muted">
          <p>Manrope for interface · Geist Mono for technical data</p>
          <p data-numeric>Weights 400 · 500 · 600 · 700</p>
        </footer>
      </div>
    </main>
  );
}
