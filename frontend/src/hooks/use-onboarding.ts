"use client";

import { queryOptions, useQuery } from "@tanstack/react-query";
import { client } from "@/lib/api/client";

export type OnboardingStep = "organization" | "profile" | "brand" | "icp";

export type OnboardingStatus = {
  is_complete: boolean;
  next_step?: OnboardingStep | null;
  organization_id?: string | null;
};

export const onboardingStatusQueryKey = ["onboarding", "status"] as const;

// TODO: replace with the generated `onboardingReadOnboardingStatus` once the
// OpenAPI client is regenerated with `npm run api:generate`.
export const onboardingStatusOptions = queryOptions({
  queryKey: onboardingStatusQueryKey,
  queryFn: async ({ signal }) => {
    const { data } = await client.get<
      { 200: OnboardingStatus },
      unknown,
      true
    >({
      security: [
        { in: "cookie", name: "outreacher_session", type: "apiKey" },
      ],
      url: "/api/v1/onboarding/status",
      signal,
      throwOnError: true,
    });
    return data;
  },
  // Progress changes after every setup step, so never trust a cached answer.
  staleTime: 0,
  retry: false,
});

export function useOnboardingStatus() {
  return useQuery({
    ...onboardingStatusOptions,
    refetchOnMount: "always",
  });
}

/** Route of the setup step the user still has to complete. */
export function onboardingStepPath(status: OnboardingStatus): string {
  const { next_step: step, organization_id: organizationId } = status;
  if (!step || step === "organization" || !organizationId) {
    return "/setup/organization";
  }
  return `/setup/${step}/${organizationId}`;
}
