"use client";

import { useMemo } from "react";
import {
  useMutation,
  useQuery,
  useQueryClient,
  type QueryKey,
} from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { ApiError } from "@/lib/api/api-error";
import {
  brandsCreateBrandMutation,
  brandsGetOrganizationBrandOptions,
  brandsGetOrganizationBrandQueryKey,
  brandsUpdateBrandMutation,
  countriesLookupCountriesOptions,
  icpsCreateIcpMutation,
  icpsDeleteIcpMutation,
  icpsListIcpsOptions,
  icpsListIcpsQueryKey,
  icpsUpdateIcpMutation,
  industriesLookupIndustriesOptions,
  languagesLookupLanguagesOptions,
  marketsLookupMarketsOptions,
  organizationProfilesCreateOrganizationProfileMutation,
  organizationProfilesGetOrganizationProfileOptions,
  organizationProfilesGetOrganizationProfileQueryKey,
  organizationProfilesUpdateOrganizationProfileMutation,
  organizationsGetOrganizationQueryKey,
  organizationsListOrganizationsOptions,
  organizationsListOrganizationsQueryKey,
  organizationsUpdateOrganizationMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type {
  BrandPublic,
  IcpCreate,
  IcpUpdate,
  OrganizationProfileCreate,
  OrganizationProfileUpdate,
  OrganizationUpdate,
} from "@/lib/api/generated/types.gen";
import type { SetupOption, SetupResource } from "@/hooks/use-organization-setup";

/** 404 means "not created yet" for the profile and brand, not a failure. */
function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

/** Retry transient failures once, never a 4xx. */
function retryUnlessClientError(failureCount: number, error: unknown) {
  if (error instanceof ApiError && error.status && error.status < 500) {
    return false;
  }
  return failureCount < 1;
}

/** Active organizations of the current user, newest first. */
export function useOrganizations() {
  return useQuery({
    ...organizationsListOrganizationsOptions({ client }),
    retry: retryUnlessClientError,
  });
}

export function useUpdateOrganization(organizationId: string) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    ...organizationsUpdateOrganizationMutation({ client }),
    retry: false,
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: organizationsListOrganizationsQueryKey({ client }),
        }),
        queryClient.invalidateQueries({
          queryKey: organizationsGetOrganizationQueryKey({
            client,
            path: { organization_id: organizationId },
          }),
        }),
      ]);
    },
  });
  return {
    updateOrganization: (body: OrganizationUpdate) =>
      mutation.mutateAsync({
        path: { organization_id: organizationId },
        body,
      }),
    isSaving: mutation.isPending,
  };
}

/** The organization profile, or `profile: null` when none was saved yet. */
export function useOrganizationProfile(organizationId: string) {
  const query = useQuery({
    ...organizationProfilesGetOrganizationProfileOptions({
      client,
      path: { organization_id: organizationId },
    }),
    retry: retryUnlessClientError,
  });
  const missing = query.isError && isNotFound(query.error);
  return {
    query,
    profile: query.data ?? null,
    isLoading: query.isPending && !missing,
    isError: query.isError && !missing,
  };
}

/** Creates the profile when it does not exist yet, otherwise updates it. */
export function useSaveProfileSettings(organizationId: string) {
  const queryClient = useQueryClient();
  const queryKey = organizationProfilesGetOrganizationProfileQueryKey({
    client,
    path: { organization_id: organizationId },
  });
  const onSuccess = (data: unknown) => {
    queryClient.setQueryData(queryKey, data as never);
  };
  const create = useMutation({
    ...organizationProfilesCreateOrganizationProfileMutation({ client }),
    retry: false,
    onSuccess,
  });
  const update = useMutation({
    ...organizationProfilesUpdateOrganizationProfileMutation({ client }),
    retry: false,
    onSuccess,
  });
  return {
    saveProfile: (
      body: OrganizationProfileCreate & OrganizationProfileUpdate,
      exists: boolean,
    ) =>
      exists
        ? update.mutateAsync({ path: { organization_id: organizationId }, body })
        : create.mutateAsync({ path: { organization_id: organizationId }, body }),
    isSaving: create.isPending || update.isPending,
  };
}

/** The brand, or `brand: null` when none was saved yet. */
export function useOrganizationBrand(organizationId: string) {
  const query = useQuery({
    ...brandsGetOrganizationBrandOptions({
      client,
      path: { organization_id: organizationId },
    }),
    retry: retryUnlessClientError,
  });
  const missing = query.isError && isNotFound(query.error);
  return {
    query,
    brand: query.data ?? null,
    isLoading: query.isPending && !missing,
    isError: query.isError && !missing,
  };
}

/** JSON part of `PATCH /brands/{id}` (`BrandUpdate` in the API). */
export type BrandUpdatePayload = Partial<
  Pick<BrandPublic, "voice" | "slang_level" | "colors" | "fonts" | "visual_style">
> & {
  remove_logo_asset_ids: string[];
  remove_font_asset_ids: string[];
  remove_brand_guide: boolean;
};

export type BrandFiles = {
  logoFiles: File[];
  fontFiles: File[];
  brandGuideFile: File | null;
};

export function useSaveBrandSettings(organizationId: string) {
  const queryClient = useQueryClient();
  const queryKey: QueryKey = brandsGetOrganizationBrandQueryKey({
    client,
    path: { organization_id: organizationId },
  });
  const onSuccess = (data: BrandPublic) => {
    queryClient.setQueryData(queryKey, data);
  };
  const create = useMutation({
    ...brandsCreateBrandMutation({ client }),
    retry: false,
    onSuccess,
  });
  const update = useMutation({
    ...brandsUpdateBrandMutation({ client }),
    retry: false,
    onSuccess,
  });
  const fileParts = (files: BrandFiles) => ({
    logo_files: files.logoFiles,
    font_files: files.fontFiles,
    brand_guide_file: files.brandGuideFile,
  });
  return {
    createBrand: (brand: Record<string, unknown>, files: BrandFiles) =>
      create.mutateAsync({
        body: {
          brand: JSON.stringify({ ...brand, organization_id: organizationId }),
          ...fileParts(files),
        },
      }),
    updateBrand: (
      brandId: string,
      brand: BrandUpdatePayload,
      files: BrandFiles,
    ) =>
      update.mutateAsync({
        path: { brand_id: brandId },
        body: { brand: JSON.stringify(brand), ...fileParts(files) },
      }),
    isSaving: create.isPending || update.isPending,
  };
}

/** ICPs of one organization, oldest first. */
export function useOrganizationIcps(organizationId: string) {
  return useQuery({
    ...icpsListIcpsOptions({
      client,
      query: { organization_id: organizationId },
    }),
    retry: retryUnlessClientError,
  });
}

export function useIcpMutations() {
  const queryClient = useQueryClient();
  // Refreshes every ICP list (per organization and unfiltered).
  const listId = icpsListIcpsQueryKey({ client })[0]._id;
  const invalidate = () =>
    queryClient.invalidateQueries({
      predicate: (query) =>
        (query.queryKey[0] as { _id?: string } | undefined)?._id === listId,
    });
  const create = useMutation({
    ...icpsCreateIcpMutation({ client }),
    retry: false,
    onSuccess: invalidate,
  });
  const update = useMutation({
    ...icpsUpdateIcpMutation({ client }),
    retry: false,
    onSuccess: invalidate,
  });
  const remove = useMutation({
    ...icpsDeleteIcpMutation({ client }),
    retry: false,
    onSuccess: invalidate,
  });
  return {
    createIcp: (body: IcpCreate) => create.mutateAsync({ body }),
    updateIcp: (icpId: string, body: IcpUpdate) =>
      update.mutateAsync({ path: { icp_id: icpId }, body }),
    deleteIcp: (icpId: string) =>
      remove.mutateAsync({ path: { icp_id: icpId } }),
    isSaving: create.isPending || update.isPending,
    isDeleting: remove.isPending,
  };
}

/**
 * Resolves saved codes to `{code, label}` picker options, keeping the given
 * order. Codes the API no longer knows fall back to the code as label.
 */
export function useLookupOptions(resource: SetupResource, codes: string[]) {
  const enabled = codes.length > 0;
  const query = { codes };
  const industries = useQuery({
    ...industriesLookupIndustriesOptions({ client, query }),
    enabled: enabled && resource === "industries",
  });
  const countries = useQuery({
    ...countriesLookupCountriesOptions({ client, query }),
    enabled: enabled && resource === "countries",
  });
  const languages = useQuery({
    ...languagesLookupLanguagesOptions({ client, query }),
    enabled: enabled && resource === "languages",
  });
  const markets = useQuery({
    ...marketsLookupMarketsOptions({ client, query: { ids: codes } }),
    enabled: enabled && resource === "markets",
  });

  const active =
    resource === "industries"
      ? industries
      : resource === "countries"
        ? countries
        : resource === "languages"
          ? languages
          : markets;
  const codesKey = codes.join("\u0000");

  return useMemo(() => {
    const list = codesKey ? codesKey.split("\u0000") : [];
    if (list.length === 0) {
      return { options: [] as SetupOption[], isLoading: false };
    }
    // A failed lookup must not block editing: show the raw codes instead.
    if (active.isError) {
      return {
        options: list.map((code) => ({ code, label: code })),
        isLoading: false,
      };
    }
    if (!active.data) {
      return { options: [] as SetupOption[], isLoading: true };
    }
    const labels = new Map<string, string>();
    if (resource === "industries" && industries.data) {
      for (const item of industries.data.data) labels.set(item.code, item.label);
    } else if (resource === "countries" && countries.data) {
      for (const item of countries.data.data) {
        labels.set(item.alpha2_code, item.name);
      }
    } else if (resource === "languages" && languages.data) {
      for (const item of languages.data.data) {
        labels.set(item.glottocode, item.name);
      }
    } else if (resource === "markets" && markets.data) {
      for (const item of markets.data.data) labels.set(item.id, item.name);
    }
    return {
      options: list.map((code) => ({ code, label: labels.get(code) ?? code })),
      isLoading: false,
    };
  }, [
    codesKey,
    resource,
    active.isError,
    active.data,
    industries.data,
    countries.data,
    languages.data,
    markets.data,
  ]);
}
