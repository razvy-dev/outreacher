"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  campaignsCreateCampaignInternationalizationMutation,
  campaignsGetCampaignInternationalizationResultsOptions,
  campaignsGetCampaignInternationalizationResultsQueryKey,
  campaignsListCampaignsQueryKey,
  campaignsStartCampaignInternationalizationMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { CampaignInternationalizationCreate } from "@/lib/api/generated/types.gen";
import { client } from "@/lib/api/client";

export function useCreateCampaignInternationalization() {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...campaignsCreateCampaignInternationalizationMutation({ client }),
    retry: false,
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: campaignsListCampaignsQueryKey({ client }),
      }),
  });

  return {
    createInternationalization: (body: CampaignInternationalizationCreate) =>
      mutation.mutateAsync({ body }),
    isCreating: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}

export function useCampaignInternationalizationResults(campaignId: string) {
  return useQuery({
    ...campaignsGetCampaignInternationalizationResultsOptions({
      client,
      path: { campaign_id: campaignId },
    }),
    refetchInterval: (query) =>
      query.state.data?.data.some(
        (item) => item.status === "pending" || item.status === "running",
      )
        ? 3000
        : false,
    retry: false,
  });
}

export function useStartCampaignInternationalization() {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...campaignsStartCampaignInternationalizationMutation({ client }),
    retry: false,
    onSuccess: (_results, variables) =>
      queryClient.setQueryData(
        campaignsGetCampaignInternationalizationResultsQueryKey({
          client,
          path: variables.path,
        }),
        _results,
      ),
  });

  return {
    startGeneration: (campaignId: string) =>
      mutation.mutateAsync({ path: { campaign_id: campaignId } }),
    isStarting: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}
