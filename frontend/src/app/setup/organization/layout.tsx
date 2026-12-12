import type { Metadata } from "next";
import type { ReactNode } from "react";
import { RequireAuth } from "@/components/auth/require-auth";

export const metadata: Metadata = {
  title: "Set up your organization · Outreacher",
};

export default function OrganizationSetupLayout({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <RequireAuth>
      <main className="material-canvas min-h-dvh p-6 sm:p-10">
        <div className="mx-auto max-w-2xl space-y-8">
          <header className="space-y-2">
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
