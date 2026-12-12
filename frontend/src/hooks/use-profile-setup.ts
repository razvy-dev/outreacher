"use client";

import { useMutation } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { organizationProfilesCreateOrganizationProfileMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { OrganizationProfileCreate } from "@/lib/api/generated/types.gen";

/**
 * Saves the organization profile (POST /organizations/{id}/profile).
 *
 * `saveProfile` resolves with the created profile and rejects with an
 * `ApiError` (409 when the organization already has a profile).
 */
export function useSaveOrganizationProfile(organizationId: string) {
  const mutation = useMutation({
    ...organizationProfilesCreateOrganizationProfileMutation({ client }),
    retry: false,
  });

  return {
    saveProfile: (profile: OrganizationProfileCreate) =>
      mutation.mutateAsync({
        path: { organization_id: organizationId },
        body: profile,
      }),
    profile: mutation.data ?? null,
    error: mutation.error,
    isSaving: mutation.isPending,
    isSaved: mutation.isSuccess,
    reset: mutation.reset,
  };
}
