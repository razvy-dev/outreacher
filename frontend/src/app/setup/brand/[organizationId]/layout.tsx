import type { Metadata } from "next";
import type { ReactNode } from "react";
import { SetupShell } from "@/components/setup/setup-shell";

export const metadata: Metadata = {
  title: "Brand · Outreacher",
};

export default function BrandSetupLayout({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <SetupShell
      step={3}
      title="Set up your brand"
      description="Your voice and visual identity, so everything we create sounds and looks like you."
    >
      {children}
    </SetupShell>
  );
}
