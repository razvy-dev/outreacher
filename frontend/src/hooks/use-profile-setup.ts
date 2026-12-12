"use client";

import { useMutation } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { organizationProfilesCreateCurrentOrganizationProfileMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { OrganizationProfileCreate } from "@/lib/api/generated/types.gen";

/**
 * Saves the organization profile (POST /organizations/profile).
 *
 * The backend resolves the active organization from the authenticated user.
 * `saveProfile` resolves with the created profile and rejects with an
 * `ApiError` (409 when the organization already has a profile).
 */
export function useSaveOrganizationProfile() {
  const mutation = useMutation({
    ...organizationProfilesCreateCurrentOrganizationProfileMutation({ client }),
    retry: false,
  });

  return {
    saveProfile: (profile: OrganizationProfileCreate) =>
      mutation.mutateAsync({
        body: profile,
      }),
    profile: mutation.data ?? null,
    error: mutation.error,
    isSaving: mutation.isPending,
    isSaved: mutation.isSuccess,
    reset: mutation.reset,
  };
}
