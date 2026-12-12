"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import {
  campaignDayItemsCreateCampaignDayItemMutation,
  campaignDayItemsDeleteCampaignDayItemMutation,
  campaignDayItemsListCampaignDayItemsOptions,
  campaignDayItemsListCampaignDayItemsQueryKey,
  campaignDayItemsUpdateCampaignDayItemMutation,
  shortsCreateShortMutation,
  shortsDeleteShortMutation,
  shortsListShortsOptions,
  shortsListShortsQueryKey,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type {
  CampaignDayItemCreate,
  CampaignDayItemUpdate,
} from "@/lib/api/generated/types.gen";

function dayItemsKey(campaignId: string) {
  return campaignDayItemsListCampaignDayItemsQueryKey({
    client,
    path: { campaign_id: campaignId },
  });
}

function shortsKey(campaignId: string) {
  return shortsListShortsQueryKey({
    client,
    query: { campaign_id: campaignId },
  });
}

/** Notes and tasks attached to campaign calendar days. */
export function useCampaignDayItems(campaignId: string) {
  return useQuery({
    ...campaignDayItemsListCampaignDayItemsOptions({
      client,
      path: { campaign_id: campaignId },
    }),
    retry: false,
  });
}

/** Creates one note or task and refreshes the campaign plan. */
export function useCreateCampaignDayItem(campaignId: string) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...campaignDayItemsCreateCampaignDayItemMutation({ client }),
    retry: false,
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: dayItemsKey(campaignId) }),
  });

  return {
    createItem: (body: CampaignDayItemCreate) =>
      mutation.mutateAsync({
        path: { campaign_id: campaignId },
        body,
      }),
    error: mutation.error,
    isSaving: mutation.isPending,
  };
}

/** Updates note text or task completion state. */
export function useUpdateCampaignDayItem(campaignId: string) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...campaignDayItemsUpdateCampaignDayItemMutation({ client }),
    retry: false,
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: dayItemsKey(campaignId) }),
  });

  return {
    updateItem: (itemId: string, body: CampaignDayItemUpdate) =>
      mutation.mutateAsync({
        path: { campaign_id: campaignId, item_id: itemId },
        body,
      }),
    error: mutation.error,
    isSaving: mutation.isPending,
  };
}

/** Deletes a note or task. */
export function useDeleteCampaignDayItem(campaignId: string) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...campaignDayItemsDeleteCampaignDayItemMutation({ client }),
    retry: false,
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: dayItemsKey(campaignId) }),
  });

  return {
    deleteItem: (itemId: string) =>
      mutation.mutateAsync({
        path: { campaign_id: campaignId, item_id: itemId },
      }),
    error: mutation.error,
    isDeleting: mutation.isPending,
  };
}

/** Uploaded short videos for one campaign. */
export function useCampaignShorts(campaignId: string, enabled = true) {
  return useQuery({
    ...shortsListShortsOptions({
      client,
      query: { campaign_id: campaignId },
    }),
    enabled,
    retry: false,
  });
}

/** Uploads one short video to a campaign day. */
export function useCreateCampaignShort(campaignId: string) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...shortsCreateShortMutation({ client }),
    retry: false,
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: shortsKey(campaignId) }),
  });

  return {
    createShort: (file: File, day: string) =>
      mutation.mutateAsync({
        body: {
          campaign_id: campaignId,
          name: file.name,
          file,
          date: `${day}T12:00:00.000Z`,
        },
      }),
    error: mutation.error,
    isUploading: mutation.isPending,
  };
}

/** Deletes a short and its backing video asset. */
export function useDeleteCampaignShort(campaignId: string) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...shortsDeleteShortMutation({ client }),
    retry: false,
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: shortsKey(campaignId) }),
  });

  return {
    deleteShort: (shortId: string) =>
      mutation.mutateAsync({
        path: { short_id: shortId },
      }),
    error: mutation.error,
    isDeleting: mutation.isPending,
  };
}
