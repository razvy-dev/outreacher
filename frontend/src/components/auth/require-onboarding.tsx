"use client";

import { redirect } from "next/navigation";
import type { ReactNode } from "react";
import { Button } from "@/components/buttons/button";
import {
  onboardingStepPath,
  useOnboardingStatus,
} from "@/hooks/use-onboarding";

/**
 * Presentation gate: sends users who have not finished organization, profile,
 * brand and ICP setup to the step they are missing. The API stays the authority.
 * Render inside `RequireAuth`.
 */
export function RequireOnboarding({ children }: { children: ReactNode }) {
  const query = useOnboardingStatus();

  if (query.isPending) {
    return (
      <p role="status" className="p-6">
        Loading your account…
      </p>
    );
  }
  if (query.isError) {
    return (
      <div className="space-y-4 p-6">
        <p role="alert">Unable to check your account setup. Please try again.</p>
        <Button
          onClick={() => void query.refetch()}
          disabled={query.isFetching}
        >
          {query.isFetching ? "Retrying…" : "Try again"}
        </Button>
      </div>
    );
  }
  if (!query.data.is_complete) {
    redirect(onboardingStepPath(query.data));
  }
  return children;
}
