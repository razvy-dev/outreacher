"use client";

import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import {
  creatorsDeleteCreatorMutation,
  creatorsListCreatorsOptions,
  creatorsListCreatorsQueryKey,
  creatorsSearchAndSaveFirstMutation,
  creatorsUpdateCreatorMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { creatorsSearchCreators as searchCreatorsCall } from "@/lib/api/generated/sdk.gen";
import type { CreatorUpdate } from "@/lib/api/generated/types.gen";

function listKey(organizationId: string) {
  return creatorsListCreatorsQueryKey({
    client,
    query: { organization_id: organizationId },
  });
}

/** All creators (influencers) owned by the given organization. */
export function useCreators(organizationId: string | null) {
  return useQuery({
    ...creatorsListCreatorsOptions({
      client,
      query: { organization_id: organizationId ?? "" },
    }),
    enabled: organizationId !== null,
    retry: (failureCount) => failureCount < 1,
  });
}

/** Fetches live platform data for a handle before the user adds it. */
export function useCreatorPreview() {
  const mutation = useMutation({
    mutationFn: async (handle: string) => {
      const { data, error } = await searchCreatorsCall({
        client,
        query: { q: handle },
      });
      if (error) throw error;
      return data;
    },
    retry: false,
  });
  return {
    preview: (handle: string) => mutation.mutateAsync(handle),
    result: mutation.data ?? null,
    error: mutation.error,
    isLoading: mutation.isPending,
    reset: mutation.reset,
  };
}

/** Searches the platforms and saves the first result of each to the org. */
export function useAddCreator(organizationId: string) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...creatorsSearchAndSaveFirstMutation({ client }),
    retry: false,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: listKey(organizationId) });
    },
  });
  return {
    addCreator: (handle: string) =>
      mutation.mutateAsync({
        query: { q: handle, organization_id: organizationId },
      }),
    error: mutation.error,
    isAdding: mutation.isPending,
    reset: mutation.reset,
  };
}

/** Edits a creator the organization owns. */
export function useUpdateCreator(organizationId: string) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...creatorsUpdateCreatorMutation({ client }),
    retry: false,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: listKey(organizationId) });
    },
  });
  return {
    updateCreator: (creatorId: string, body: CreatorUpdate) =>
      mutation.mutateAsync({
        path: { creator_id: creatorId },
        query: { organization_id: organizationId },
        body,
      }),
    error: mutation.error,
    isSaving: mutation.isPending,
  };
}

/** Removes a creator from the organization. */
export function useDeleteCreator(organizationId: string) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...creatorsDeleteCreatorMutation({ client }),
    retry: false,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: listKey(organizationId) });
    },
  });
  return {
    deleteCreator: (creatorId: string) =>
      mutation.mutateAsync({
        path: { creator_id: creatorId },
        query: { organization_id: organizationId },
      }),
    error: mutation.error,
    isDeleting: mutation.isPending,
  };
}
