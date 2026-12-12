import type { Metadata } from "next";
import type { ReactNode } from "react";
import { RequireAuth } from "@/components/auth/require-auth";

export const metadata: Metadata = {
  title: "Set up your organization · Outreacher",
};

const SETUP_STEPS = ["Organization", "ICP", "Product"];
const CURRENT_STEP = 0;

export default function OrganizationSetupLayout({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <RequireAuth>
      <main className="material-canvas min-h-dvh p-6 sm:p-10">
        <div className="mx-auto max-w-2xl space-y-8">
          <nav aria-label="Setup progress">
            <ol className="flex items-center gap-3">
              {SETUP_STEPS.map((label, index) => {
                const isCurrent = index === CURRENT_STEP;
                return (
                  <li
                    key={label}
                    aria-current={isCurrent ? "step" : undefined}
                    className="flex min-w-0 flex-1 flex-col gap-2"
                  >
                    <span
                      aria-hidden="true"
                      className={`h-1 rounded-full ${
                        isCurrent ? "bg-brand" : "bg-border-subtle"
                      }`}
                    />
                    <span
                      className={`truncate text-xs font-medium ${
                        isCurrent ? "text-ink" : "text-ink-muted"
                      }`}
                    >
                      {index + 1}. {label}
                    </span>
                  </li>
                );
              })}
            </ol>
          </nav>

          <header className="space-y-2">
            <p className="text-sm font-medium text-brand">
              Step {CURRENT_STEP + 1} of {SETUP_STEPS.length}
            </p>
            <h1 className="text-3xl font-semibold">Set up your organization</h1>
            <p className="text-ink-secondary">
              Tell us about your company so campaigns can start from the right
              context.
            </p>
          </header>
          {children}
        </div>
      </main>
    </RequireAuth>
  );
}
