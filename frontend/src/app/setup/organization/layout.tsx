import type { Metadata } from "next";
import type { ReactNode } from "react";
import { SetupShell } from "@/components/setup/setup-shell";

export const metadata: Metadata = {
  title: "Set up your organization · Outreacher",
};

export default function OrganizationSetupLayout({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <SetupShell
      step={1}
      title="Set up your organization"
      description="Tell us about your company so campaigns can start from the right context."
    >
      {children}
    </SetupShell>
  );
}
