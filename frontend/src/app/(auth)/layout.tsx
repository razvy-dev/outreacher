import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Your account · Outreacher",
};

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="material-canvas relative flex min-h-dvh flex-1 flex-col overflow-hidden">
      <div
        className="material-atmosphere pointer-events-none absolute inset-0"
        aria-hidden="true"
      />
      <header className="relative mx-auto flex w-full max-w-7xl items-center px-6 py-7 sm:px-10 lg:px-16">
        <Link
          href="/login"
          className="flex items-center gap-3 text-lg font-bold tracking-tight focus-visible:rounded focus-visible:outline-2 focus-visible:outline-brand focus-visible:outline-offset-4"
          aria-label="Outreacher sign in"
        >
          <span
            className="flex size-9 items-center justify-center rounded-xl bg-brand text-brand-foreground"
            aria-hidden="true"
          >
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
              <path
                d="M5 17 17 5M6 5h11v11M5 11v8h8"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </span>
          Outreacher
        </Link>
      </header>
      <main className="relative mx-auto grid w-full max-w-7xl flex-1 items-center gap-16 px-6 pb-12 pt-6 sm:px-10 lg:grid-cols-2 lg:px-16 lg:py-12">
        <aside className="hidden max-w-md lg:block">
          <h2 className="text-5xl font-semibold leading-[1.12] tracking-[-0.04em] xl:text-6xl">
            Every connection
            <br />
            starts with
            <br />
            <span className="text-brand">a conversation.</span>
          </h2>
          <p className="mt-7 max-w-sm text-base leading-7 text-ink-secondary">
            A focused space for your outreach. Bring your contacts, campaigns,
            and conversations together.
          </p>
          <div className="mt-14 border-t border-border-subtle pt-6">
            <p className="text-sm font-medium text-ink">
              Reach out. Follow up. Keep the conversation going.
            </p>
            <p className="mt-2 text-sm text-ink-muted">
              Make room for the relationships that matter.
            </p>
          </div>
        </aside>
        <section
          className="relative mx-auto w-full max-w-md lg:ml-auto lg:mr-0"
          aria-label="Your account"
        >
          <div
            className="material-refraction-field pointer-events-none absolute -inset-12 [mask-image:radial-gradient(ellipse,black_35%,transparent_72%)]"
            aria-hidden="true"
          />
          <div className="material-glass relative rounded-2xl p-6 sm:p-10">
            {children}
          </div>
        </section>
      </main>
      <footer className="relative mx-auto w-full max-w-7xl px-6 pb-6 text-xs text-ink-muted sm:px-10 lg:px-16">
        Outreacher · Built for meaningful connections.
      </footer>
    </div>
  );
}
