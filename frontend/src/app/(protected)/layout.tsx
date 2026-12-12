import type { ReactNode } from "react";
import { RequireAuth } from "@/components/auth/require-auth";
import { RequireOnboarding } from "@/components/auth/require-onboarding";

export default function ProtectedLayout({ children }: { children: ReactNode }) {
  return (
    <RequireAuth>
      <RequireOnboarding>{children}</RequireOnboarding>
    </RequireAuth>
  );
}
