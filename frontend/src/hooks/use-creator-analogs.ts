"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { hasRunningJob } from "@/components/campaigns/workflow/creators/creator-analogs-utils";
import { useStaleNotice } from "@/components/campaigns/workflow/creators/stale-notice";
import { apiErrorCode } from "@/components/campaigns/workflow/workflow-utils";
import { client } from "@/lib/api/client";
import {
  campaignWorkflowDecideCreatorOutreachDraftMutation,
  campaignWorkflowDecideSourceCreatorRoleMutation,
  campaignWorkflowGenerateCreatorOutreachDraftsMutation,
  campaignWorkflowGetCreatorAnalogsOptions,
  campaignWorkflowGetCreatorAnalogsQueryKey,
  campaignWorkflowLinkCreatorCandidateToLibraryMutation,
  campaignWorkflowProposeSourceCreatorRoleMutation,
  campaignWorkflowStartCreatorDiscoveryMutation,
  campaignWorkflowUpdateCreatorCandidateMutation,
  campaignWorkflowUpdateCreatorOutreachDraftMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type {
  CandidateLibraryLink,
  CandidateUpdate,
  CreatorAnalogsOverview,
  OutreachDraftDecision,
  OutreachDraftUpdate,
  OutreachDraftsGenerate,
  SourceRoleDecision,
} from "@/lib/api/generated/types.gen";

const POLL_INTERVAL_MS = 3000;

export function overviewKey(runId: string) {
  return campaignWorkflowGetCreatorAnalogsQueryKey({
    client,
    path: { run_id: runId },
  });
}

/**
 * Creator analogs of one run (GET .../creator-analogs).
 *
 * Like the other review queries this never refetches on focus or reconnect.
 * The one exception to REVIEW_QUERY_OPTIONS is interval polling, and it runs
 * only while a job that the user started from this panel is running.
 */
export function useCreatorAnalogs(runId: string) {
  return useQuery({
    ...campaignWorkflowGetCreatorAnalogsOptions({
      client,
      path: { run_id: runId },
    }),
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: false,
    refetchInterval: (query) =>
      hasRunningJob(query.state.data) ? POLL_INTERVAL_MS : false,
  });
}

/** Cache helpers shared by every analogs mutation of one run. */
function useOverviewCache(runId: string) {
  const queryClient = useQueryClient();
  const { notifyStale, clearStale } = useStaleNotice();
  const key = overviewKey(runId);

  return {
    setOverview: (overview: CreatorAnalogsOverview) => {
      queryClient.setQueryData(key, overview);
      clearStale();
    },
    refetchOverview: () => queryClient.invalidateQueries({ queryKey: key }),
    handleError: (error: unknown) => {
      if (apiErrorCode(error) === "creator_analogs_stale") {
        notifyStale();
        void queryClient.invalidateQueries({ queryKey: key });
      }
    },
    invalidateCreatorLibrary: () =>
      queryClient.invalidateQueries({
        predicate: (query) => {
          const first = query.queryKey[0] as { _id?: unknown } | undefined;
          return first?._id === "creatorsListCreators";
        },
      }),
  };
}

type MutationCallbacks = { onSuccess?: () => void };

/* ---------------------------------------------------------------------------
 * Job mutations: return 202 immediately. onSettled refetches the overview so
 * polling starts as soon as the attempt shows as running.
 * ------------------------------------------------------------------------- */

/** Reads the campaign materials and proposes the source creator and role. */
export function useProposeSourceRole(runId: string) {
  const cache = useOverviewCache(runId);
  const mutation = useMutation({
    ...campaignWorkflowProposeSourceCreatorRoleMutation({ client }),
    retry: false,
    onSettled: () => cache.refetchOverview(),
  });

  return {
    propose: () => mutation.mutate({ path: { run_id: runId } }),
    isPending: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}

/** Starts the public-source search for comparable creators. */
export function useStartCreatorDiscovery(runId: string) {
  const cache = useOverviewCache(runId);
  const mutation = useMutation({
    ...campaignWorkflowStartCreatorDiscoveryMutation({ client }),
    retry: false,
    onSettled: () => cache.refetchOverview(),
  });

  return {
    start: () => mutation.mutate({ path: { run_id: runId } }),
    isPending: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}

/** Generates outreach drafts for selected candidates. Drafts are never sent. */
export function useGenerateOutreachDrafts(runId: string) {
  const cache = useOverviewCache(runId);
  const mutation = useMutation({
    ...campaignWorkflowGenerateCreatorOutreachDraftsMutation({ client }),
    retry: false,
    onSettled: () => cache.refetchOverview(),
  });

  return {
    generate: (body: OutreachDraftsGenerate) =>
      mutation.mutate({ path: { run_id: runId }, body }),
    isPending: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}

/* ---------------------------------------------------------------------------
 * Synchronous mutations: the response is the fresh overview. No optimistic
 * updates; a 409 `creator_analogs_stale` refetches so the user sees the truth.
 * Create one hook instance per card or row so pending state stays per item.
 * ------------------------------------------------------------------------- */

/** Confirms, corrects or rejects (no creator) the source role. */
export function useDecideSourceRole(runId: string) {
  const cache = useOverviewCache(runId);
  const mutation = useMutation({
    ...campaignWorkflowDecideSourceCreatorRoleMutation({ client }),
    retry: false,
    onSuccess: cache.setOverview,
    onError: cache.handleError,
  });

  return {
    decide: (body: SourceRoleDecision, callbacks?: MutationCallbacks) =>
      mutation.mutate({ path: { run_id: runId }, body }, callbacks),
    isPending: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}

/** Dismisses or restores one candidate. */
export function useUpdateCreatorCandidate(runId: string, candidateId: string) {
  const cache = useOverviewCache(runId);
  const mutation = useMutation({
    ...campaignWorkflowUpdateCreatorCandidateMutation({ client }),
    retry: false,
    onSuccess: cache.setOverview,
    onError: cache.handleError,
  });

  return {
    update: (body: CandidateUpdate) =>
      mutation.mutate({
        path: { run_id: runId, candidate_id: candidateId },
        body,
      }),
    isPending: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}

/** Saves one candidate to the creator library (matches before creating). */
export function useLinkCandidateToLibrary(runId: string, candidateId: string) {
  const cache = useOverviewCache(runId);
  const mutation = useMutation({
    ...campaignWorkflowLinkCreatorCandidateToLibraryMutation({ client }),
    retry: false,
    onSuccess: (overview) => {
      cache.setOverview(overview);
      void cache.invalidateCreatorLibrary();
    },
    onError: cache.handleError,
  });

  return {
    link: (body: CandidateLibraryLink) =>
      mutation.mutate({
        path: { run_id: runId, candidate_id: candidateId },
        body,
      }),
    isPending: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}

/** Saves a new version of one outreach draft. */
export function useUpdateOutreachDraft(runId: string, draftId: string) {
  const cache = useOverviewCache(runId);
  const mutation = useMutation({
    ...campaignWorkflowUpdateCreatorOutreachDraftMutation({ client }),
    retry: false,
    onSuccess: cache.setOverview,
    onError: cache.handleError,
  });

  return {
    save: (body: OutreachDraftUpdate, callbacks?: MutationCallbacks) =>
      mutation.mutate(
        { path: { run_id: runId, draft_id: draftId }, body },
        callbacks,
      ),
    isPending: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}

/** Approves or rejects one outreach draft. Neither action sends anything. */
export function useDecideOutreachDraft(runId: string, draftId: string) {
  const cache = useOverviewCache(runId);
  const mutation = useMutation({
    ...campaignWorkflowDecideCreatorOutreachDraftMutation({ client }),
    retry: false,
    onSuccess: cache.setOverview,
    onError: cache.handleError,
  });

  return {
    decide: (body: OutreachDraftDecision, callbacks?: MutationCallbacks) =>
      mutation.mutate(
        { path: { run_id: runId, draft_id: draftId }, body },
        callbacks,
      ),
    isPending: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}
