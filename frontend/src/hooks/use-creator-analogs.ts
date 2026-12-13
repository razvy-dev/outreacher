"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import {
  campaignWorkflowAddManualCreatorCandidateMutation,
  campaignWorkflowConfirmSourceCreatorRoleMutation,
  campaignWorkflowDiscoverCreatorAnalogsMutation,
  campaignWorkflowExtractSourceCreatorRoleMutation,
  campaignWorkflowGenerateCreatorOutreachDraftsMutation,
  campaignWorkflowGetCreatorAnalogsOverviewOptions,
  campaignWorkflowGetCreatorAnalogsOverviewQueryKey,
  campaignWorkflowLinkCreatorCandidateToLibraryMutation,
  campaignWorkflowUpdateCreatorOutreachDraftMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type {
  CreatorDiscoverRequest,
  GenerateOutreachDraftsRequest,
  ManualCreatorCandidateRequest,
  OutreachDraftUpdateRequest,
  SourceCreatorRoleConfirmRequest,
} from "@/lib/api/generated/types.gen";

const REVIEW_QUERY_OPTIONS = {
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
  retry: false,
} as const;

export function useCreatorAnalogsOverview(runId: string) {
  return useQuery({
    ...campaignWorkflowGetCreatorAnalogsOverviewOptions({
      client,
      path: { run_id: runId },
    }),
    ...REVIEW_QUERY_OPTIONS,
  });
}

function useInvalidateCreatorAnalogs(runId: string) {
  const queryClient = useQueryClient();
  return () =>
    queryClient.invalidateQueries({
      queryKey: campaignWorkflowGetCreatorAnalogsOverviewQueryKey({
        client,
        path: { run_id: runId },
      }),
    });
}

export function useExtractSourceCreatorRole(runId: string) {
  const invalidate = useInvalidateCreatorAnalogs(runId);
  const mutation = useMutation({
    ...campaignWorkflowExtractSourceCreatorRoleMutation({ client }),
    retry: false,
    onSettled: () => invalidate(),
  });
  return {
    extract: () => mutation.mutateAsync({ path: { run_id: runId } }),
    isExtracting: mutation.isPending,
    error: mutation.error,
  };
}

export function useConfirmSourceCreatorRole(runId: string) {
  const invalidate = useInvalidateCreatorAnalogs(runId);
  const mutation = useMutation({
    ...campaignWorkflowConfirmSourceCreatorRoleMutation({ client }),
    retry: false,
    onSettled: () => invalidate(),
  });
  return {
    confirm: (body: SourceCreatorRoleConfirmRequest) =>
      mutation.mutateAsync({ path: { run_id: runId }, body }),
    isConfirming: mutation.isPending,
    error: mutation.error,
  };
}

export function useDiscoverCreatorAnalogs(runId: string) {
  const invalidate = useInvalidateCreatorAnalogs(runId);
  const mutation = useMutation({
    ...campaignWorkflowDiscoverCreatorAnalogsMutation({ client }),
    retry: false,
    onSettled: () => invalidate(),
  });
  return {
    discover: (body: CreatorDiscoverRequest = { max_candidates_per_category: 4 }) =>
      mutation.mutateAsync({ path: { run_id: runId }, body }),
    isDiscovering: mutation.isPending,
    error: mutation.error,
  };
}

export function useAddManualCreatorCandidate(runId: string) {
  const invalidate = useInvalidateCreatorAnalogs(runId);
  const mutation = useMutation({
    ...campaignWorkflowAddManualCreatorCandidateMutation({ client }),
    retry: false,
    onSettled: () => invalidate(),
  });
  return {
    addManual: (body: ManualCreatorCandidateRequest) =>
      mutation.mutateAsync({ path: { run_id: runId }, body }),
    isAdding: mutation.isPending,
    error: mutation.error,
  };
}

export function useLinkCreatorToLibrary(runId: string) {
  const invalidate = useInvalidateCreatorAnalogs(runId);
  const mutation = useMutation({
    ...campaignWorkflowLinkCreatorCandidateToLibraryMutation({ client }),
    retry: false,
    onSettled: () => invalidate(),
  });
  return {
    linkCandidate: (candidateId: string) =>
      mutation.mutateAsync({ path: { run_id: runId, candidate_id: candidateId } }),
    isLinking: mutation.isPending,
    error: mutation.error,
  };
}

export function useGenerateOutreachDrafts(runId: string) {
  const invalidate = useInvalidateCreatorAnalogs(runId);
  const mutation = useMutation({
    ...campaignWorkflowGenerateCreatorOutreachDraftsMutation({ client }),
    retry: false,
    onSettled: () => invalidate(),
  });
  return {
    generate: (body: GenerateOutreachDraftsRequest = {}) =>
      mutation.mutateAsync({ path: { run_id: runId }, body }),
    isGenerating: mutation.isPending,
    error: mutation.error,
  };
}

export function useUpdateOutreachDraft(runId: string) {
  const invalidate = useInvalidateCreatorAnalogs(runId);
  const mutation = useMutation({
    ...campaignWorkflowUpdateCreatorOutreachDraftMutation({ client }),
    retry: false,
    onSettled: () => invalidate(),
  });
  return {
    updateDraft: (draftId: string, body: OutreachDraftUpdateRequest) =>
      mutation.mutateAsync({ path: { run_id: runId, draft_id: draftId }, body }),
    isUpdating: mutation.isPending,
    error: mutation.error,
  };
}
