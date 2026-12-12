"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import {
  assetsGetAssetOptions,
  assetsUploadAssetMutation,
  campaignsCreateCampaignMutation,
  campaignsGetCampaignOptions,
  campaignsGetCampaignQueryKey,
  campaignsListCampaignsOptions,
  campaignsListCampaignsQueryKey,
  campaignsUpdateCampaignMutation,
  countriesLookupCountriesOptions,
  languagesLookupLanguagesOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type {
  AssetPublic,
  CampaignCreate,
  CampaignUpdate,
} from "@/lib/api/generated/types.gen";

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function isCampaignId(value: string | undefined): value is string {
  return value !== undefined && UUID_PATTERN.test(value);
}

/** All campaigns of the organization, newest first (GET /campaigns/). */
export function useCampaigns() {
  return useQuery({
    ...campaignsListCampaignsOptions({ client }),
    select: (response) =>
      [...response.data].sort((a, b) =>
        b.updated_at.localeCompare(a.updated_at),
      ),
  });
}

/** A saved campaign with its latest input version (404 when it is not ours). */
export function useCampaign(campaignId: string | undefined) {
  return useQuery({
    ...campaignsGetCampaignOptions({
      client,
      path: { campaign_id: campaignId ?? "" },
    }),
    enabled: isCampaignId(campaignId),
    retry: false,
  });
}

/** Creates a campaign and its first input version (POST /campaigns/). */
export function useCreateCampaign() {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...campaignsCreateCampaignMutation({ client }),
    retry: false,
    onSuccess: (campaign) => {
      // Seed the cache so the saved-campaign page opens without a spinner.
      queryClient.setQueryData(
        campaignsGetCampaignQueryKey({
          client,
          path: { campaign_id: campaign.id },
        }),
        campaign,
      );
      return queryClient.invalidateQueries({
        queryKey: campaignsListCampaignsQueryKey({ client }),
      });
    },
  });

  return {
    createCampaign: (campaign: CampaignCreate) =>
      mutation.mutateAsync({ body: campaign }),
    isSaving: mutation.isPending,
    reset: mutation.reset,
  };
}

/**
 * Updates a campaign (PATCH /campaigns/{id}).
 *
 * The API rejects empty bodies and `null` values, and every changed input
 * field appends a new input version, so callers send only what changed.
 */
export function useUpdateCampaign() {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...campaignsUpdateCampaignMutation({ client }),
    retry: false,
    onSuccess: (campaign) => {
      queryClient.setQueryData(
        campaignsGetCampaignQueryKey({
          client,
          path: { campaign_id: campaign.id },
        }),
        campaign,
      );
      return queryClient.invalidateQueries({
        queryKey: campaignsListCampaignsQueryKey({ client }),
      });
    },
  });

  return {
    updateCampaign: (campaignId: string, changes: CampaignUpdate) =>
      mutation.mutateAsync({
        path: { campaign_id: campaignId },
        body: changes,
      }),
    isSaving: mutation.isPending,
    reset: mutation.reset,
  };
}

/** Uploads one reference file for a campaign (POST /assets/). */
export function useUploadCampaignFile() {
  const mutation = useMutation({
    ...assetsUploadAssetMutation({ client }),
    retry: false,
  });

  return {
    uploadFile: (file: File): Promise<AssetPublic> =>
      mutation.mutateAsync({
        body: { kind: "reference_ad", origin: file.name, file },
      }),
    isUploading: mutation.isPending,
  };
}

/** Metadata of an already saved asset (used to name saved campaign files). */
export function useAsset(assetId: string) {
  return useQuery({
    ...assetsGetAssetOptions({ client, path: { asset_id: assetId } }),
    retry: false,
    staleTime: Infinity,
  });
}

/** Display names of the saved source country and language (code fallback). */
export function useSourceLabels(
  countryCode: string | undefined,
  languageCode: string | undefined,
) {
  const country = useQuery({
    ...countriesLookupCountriesOptions({
      client,
      query: { codes: countryCode ? [countryCode] : [] },
    }),
    enabled: Boolean(countryCode),
    staleTime: Infinity,
    retry: false,
  });
  const language = useQuery({
    ...languagesLookupLanguagesOptions({
      client,
      query: { codes: languageCode ? [languageCode] : [] },
    }),
    enabled: Boolean(languageCode),
    staleTime: Infinity,
    retry: false,
  });

  const countryMatch = country.data?.data.find(
    (item) => item.alpha2_code === countryCode,
  );
  const languageMatch = language.data?.data.find(
    (item) => item.glottocode === languageCode,
  );

  return {
    isLoading: country.isLoading || language.isLoading,
    countryLabel: countryMatch?.name ?? countryCode ?? "",
    languageLabel: languageMatch?.name ?? languageCode ?? "",
  };
}
