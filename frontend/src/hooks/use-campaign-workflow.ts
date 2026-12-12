"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import {
  assetsGetAssetUrlOptions,
  campaignWorkflowCreateCampaignWorkflowApprovalMutation,
  campaignWorkflowGetCampaignWorkflowExportOptions,
  campaignWorkflowGetCampaignWorkflowRunOptions,
  campaignWorkflowListCampaignWorkflowRunsOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { CampaignWorkflowApprovalCreate } from "@/lib/api/generated/types.gen";

/*
 * Review data must not change underneath a reviewer: these queries never
 * refetch on focus or on an interval. Users refresh explicitly, and every
 * decision (or stale-hash conflict) invalidates the run list and detail.
 */
const REVIEW_QUERY_OPTIONS = {
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
  retry: false,
} as const;

/** Workflow runs of one campaign, newest first (GET /campaign-workflow-runs/). */
export function useCampaignWorkflowRuns(campaignId: string) {
  return useQuery({
    ...campaignWorkflowListCampaignWorkflowRunsOptions({
      client,
      query: { campaign_id: campaignId },
    }),
    ...REVIEW_QUERY_OPTIONS,
  });
}

/** Attempts, artifacts and approvals of one run. */
export function useCampaignWorkflowRun(runId: string | null) {
  return useQuery({
    ...campaignWorkflowGetCampaignWorkflowRunOptions({
      client,
      path: { run_id: runId ?? "" },
    }),
    ...REVIEW_QUERY_OPTIONS,
    enabled: runId !== null,
  });
}

/** N26 export manifest; 409 `final_approval_required` until final approval. */
export function useCampaignWorkflowExport(runId: string) {
  return useQuery({
    ...campaignWorkflowGetCampaignWorkflowExportOptions({
      client,
      path: { run_id: runId },
    }),
    ...REVIEW_QUERY_OPTIONS,
  });
}

/** Short-lived signed URL for a private asset, fetched only when requested. */
export function useAssetUrl(assetId: string, enabled: boolean) {
  return useQuery({
    ...assetsGetAssetUrlOptions({
      client,
      path: { asset_id: assetId },
    }),
    ...REVIEW_QUERY_OPTIONS,
    enabled,
    staleTime: 60_000,
  });
}

/** Invalidates every campaign-workflow query (runs, detail and export). */
export function useRefreshCampaignWorkflow() {
  const queryClient = useQueryClient();
  return () =>
    queryClient.invalidateQueries({
      predicate: (query) => {
        const key = query.queryKey[0] as { _id?: unknown } | undefined;
        return (
          typeof key?._id === "string" &&
          key._id.startsWith("campaignWorkflow")
        );
      },
    });
}

/**
 * Records a human decision bound to the exact artifact hash on screen.
 * No optimistic update: the UI changes only after the server accepts it.
 */
export function useRecordWorkflowApproval(runId: string) {
  const refresh = useRefreshCampaignWorkflow();
  const mutation = useMutation({
    ...campaignWorkflowCreateCampaignWorkflowApprovalMutation({ client }),
    retry: false,
    onSettled: () => refresh(),
  });

  return {
    record: (body: CampaignWorkflowApprovalCreate) =>
      mutation.mutateAsync({ path: { run_id: runId }, body }),
    isRecording: mutation.isPending,
  };
}
