import type { ReactNode } from "react";
import { RequireAuth } from "@/components/auth/require-auth";

export const SETUP_STEPS = ["Organization", "Profile", "Brand", "ICP"] as const;

type SetupShellProps = {
  /** 1-based position of the current step in `SETUP_STEPS`. */
  step: number;
  title: string;
  description: string;
  children: ReactNode;
};

/** Page frame shared by every onboarding step: progress, heading, content. */
export function SetupShell({
  step,
  title,
  description,
  children,
}: SetupShellProps) {
  return (
    <RequireAuth>
      <main className="material-canvas min-h-dvh p-6 sm:p-10">
        <div className="mx-auto max-w-2xl space-y-8">
          <nav aria-label="Setup progress">
            <ol className="flex items-center gap-3">
              {SETUP_STEPS.map((label, index) => {
                const position = index + 1;
                const isCurrent = position === step;
                const isDone = position < step;
                return (
                  <li
                    key={label}
                    aria-current={isCurrent ? "step" : undefined}
                    className="flex min-w-0 flex-1 flex-col gap-2"
                  >
                    <span
                      aria-hidden="true"
                      className={`h-1 rounded-full ${
                        isCurrent || isDone ? "bg-brand" : "bg-border-subtle"
                      } ${isDone ? "opacity-50" : ""}`}
                    />
                    <span
                      className={`truncate text-xs font-medium ${
                        isCurrent ? "text-ink" : "text-ink-muted"
                      }`}
                    >
                      {position}. {label}
                      {isDone && <span className="sr-only"> (completed)</span>}
                    </span>
                  </li>
                );
              })}
            </ol>
          </nav>

          <header className="space-y-2">
            <p className="text-sm font-medium text-brand">
              Step {step} of {SETUP_STEPS.length}
            </p>
            <h1 className="text-3xl font-semibold">{title}</h1>
            <p className="text-ink-secondary">{description}</p>
          </header>

          {children}
        </div>
      </main>
    </RequireAuth>
  );
}
