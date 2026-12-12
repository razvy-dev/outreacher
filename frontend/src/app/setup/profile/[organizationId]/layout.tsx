import type { Metadata } from "next";
import type { ReactNode } from "react";
import { SetupShell } from "@/components/setup/setup-shell";

export const metadata: Metadata = {
  title: "Organization profile · Outreacher",
};

export default function ProfileSetupLayout({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <SetupShell
      step={2}
      title="Tell us about your organization"
      description="A short description, how you position yourself and the markets you care about."
    >
      {children}
    </SetupShell>
  );
}
