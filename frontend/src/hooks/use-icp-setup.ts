"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import {
  icpsCreateIcpMutation,
  icpsListIcpsOptions,
  icpsListIcpsQueryKey,
  organizationsGetOrganizationOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { IcpCreate } from "@/lib/api/generated/types.gen";

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function isOrganizationId(value: string | undefined): value is string {
  return value !== undefined && UUID_PATTERN.test(value);
}

/** The organization the ICP is being defined for (404 when it is not ours). */
export function useSetupOrganization(organizationId: string | undefined) {
  const isValid = isOrganizationId(organizationId);
  return useQuery({
    ...organizationsGetOrganizationOptions({
      client,
      path: { organization_id: organizationId ?? "" },
    }),
    enabled: isValid,
    retry: false,
  });
}

/** The ICP already saved for this organization, if any (resume support). */
export function useOrganizationIcp(organizationId: string | undefined) {
  const query = useQuery({
    ...icpsListIcpsOptions({ client }),
    enabled: isOrganizationId(organizationId),
    retry: false,
  });
  const icp =
    query.data?.data.find((item) => item.organization_id === organizationId) ??
    null;
  return { query, icp };
}

/**
 * Saves the ICP (POST /icps/).
 *
 * `saveIcp` resolves with the created ICP and rejects with an `ApiError`.
 */
export function useSaveIcp() {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...icpsCreateIcpMutation({ client }),
    retry: false,
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: icpsListIcpsQueryKey({ client }),
      }),
  });

  return {
    saveIcp: (icp: IcpCreate) => mutation.mutateAsync({ body: icp }),
    icp: mutation.data ?? null,
    error: mutation.error,
    isSaving: mutation.isPending,
    isSaved: mutation.isSuccess,
    reset: mutation.reset,
  };
}
