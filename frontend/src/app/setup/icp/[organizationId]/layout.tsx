import type { Metadata } from "next";
import type { ReactNode } from "react";
import { SetupShell } from "@/components/setup/setup-shell";

export const metadata: Metadata = {
  title: "Define your ICP · Outreacher",
};

export default function IcpSetupLayout({ children }: { children: ReactNode }) {
  return (
    <SetupShell
      step={4}
      title="Define your ideal customer"
      description="Describe who you want to reach. Only the name is required, and you can add more than one ICP."
    >
      {children}
    </SetupShell>
  );
}
