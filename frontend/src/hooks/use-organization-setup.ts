"use client";

import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import {
  countriesReadCountriesOptions,
  countriesReadCountryDefaultLanguageOptions,
  countriesSearchCountriesOptions,
  industriesReadIndustriesOptions,
  industriesSearchIndustriesOptions,
  languagesReadLanguagesOptions,
  languagesSearchLanguagesOptions,
  marketsReadMarketsOptions,
  marketsSearchMarketsOptions,
  organizationsCreateOrganizationMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { OrganizationCreate } from "@/lib/api/generated/types.gen";
import { debounce } from "@/utils/debounce";

const PAGE_SIZE = 50;
const SEARCH_DEBOUNCE_MS = 250;

export type SetupResource =
  | "industries"
  | "countries"
  | "languages"
  | "markets";

export type SetupOption = {
  code: string;
  label: string;
};

type UseOrganizationSetupOptions = {
  enabled: boolean;
  resource?: SetupResource;
};

/**
 * Saves the organization from the setup form (POST /organizations/).
 *
 * `saveOrganization` resolves with the created organization and rejects with
 * an `ApiError` when the API refuses the payload.
 */
export function useSaveOrganization() {
  const mutation = useMutation({
    ...organizationsCreateOrganizationMutation({ client }),
    retry: false,
  });

  return {
    saveOrganization: (organization: OrganizationCreate) =>
      mutation.mutateAsync({ body: organization }),
    organization: mutation.data ?? null,
    error: mutation.error,
    isSaving: mutation.isPending,
    isSaved: mutation.isSuccess,
    reset: mutation.reset,
  };
}

/** Fetches the primary national language associated with a selected country. */
export function useCountryDefaultLanguage(countryCode: string | null) {
  return useQuery({
    ...countriesReadCountryDefaultLanguageOptions({
      client,
      path: { alpha2_code: countryCode ?? "" },
    }),
    enabled: Boolean(countryCode),
    staleTime: Infinity,
  });
}

/** Read-only API interactions (list + search) used by the setup pickers. */
export function useOrganizationSetup({
  enabled,
  resource = "industries",
}: UseOrganizationSetupOptions) {
  const [search, setSearchValue] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [limit, setLimit] = useState(PAGE_SIZE);

  const applySearch = useMemo(
    () =>
      debounce((value: string) => {
        setDebouncedSearch(value.trim());
        setLimit(PAGE_SIZE);
      }, SEARCH_DEBOUNCE_MS),
    [],
  );

  useEffect(() => applySearch.cancel, [applySearch]);

  const setSearch = (value: string) => {
    setSearchValue(value);
    applySearch(value);
  };

  const isSearching = debouncedSearch.length > 0;
  const isListEnabled = enabled && !isSearching;
  const isSearchEnabled = enabled && isSearching;

  const industriesList = useQuery({
    ...industriesReadIndustriesOptions({ client, query: { limit } }),
    enabled: isListEnabled && resource === "industries",
    placeholderData: (previous) => previous,
  });
  const industriesSearch = useQuery({
    ...industriesSearchIndustriesOptions({
      client,
      query: { q: debouncedSearch, limit },
    }),
    enabled: isSearchEnabled && resource === "industries",
    placeholderData: (previous) => previous,
  });

  const countriesList = useQuery({
    ...countriesReadCountriesOptions({ client, query: { limit } }),
    enabled: isListEnabled && resource === "countries",
    placeholderData: (previous) => previous,
  });
  const countriesSearch = useQuery({
    ...countriesSearchCountriesOptions({
      client,
      query: { q: debouncedSearch, limit },
    }),
    enabled: isSearchEnabled && resource === "countries",
    placeholderData: (previous) => previous,
  });

  const languagesList = useQuery({
    ...languagesReadLanguagesOptions({ client, query: { limit } }),
    enabled: isListEnabled && resource === "languages",
    placeholderData: (previous) => previous,
  });
  const languagesSearch = useQuery({
    ...languagesSearchLanguagesOptions({
      client,
      query: { q: debouncedSearch, limit },
    }),
    enabled: isSearchEnabled && resource === "languages",
    placeholderData: (previous) => previous,
  });

  const marketsList = useQuery({
    ...marketsReadMarketsOptions({ client, query: { limit } }),
    enabled: isListEnabled && resource === "markets",
    placeholderData: (previous) => previous,
  });
  const marketsSearch = useQuery({
    ...marketsSearchMarketsOptions({
      client,
      query: { q: debouncedSearch, limit },
    }),
    enabled: isSearchEnabled && resource === "markets",
    placeholderData: (previous) => previous,
  });

  let activeQuery;
  let options: SetupOption[];

  if (resource === "markets") {
    activeQuery = isSearching ? marketsSearch : marketsList;
    options = (activeQuery.data?.data ?? []).map((market) => ({
      code: market.id,
      label: market.name,
    }));
  } else if (resource === "countries") {
    activeQuery = isSearching ? countriesSearch : countriesList;
    options = (activeQuery.data?.data ?? []).map((country) => ({
      code: country.alpha2_code,
      label: country.name,
    }));
  } else if (resource === "languages") {
    activeQuery = isSearching ? languagesSearch : languagesList;
    options = (activeQuery.data?.data ?? []).map((language) => ({
      code: language.glottocode,
      label: language.name,
    }));
  } else {
    activeQuery = isSearching ? industriesSearch : industriesList;
    options = (activeQuery.data?.data ?? []).map((industry) => ({
      code: industry.code,
      label: industry.label,
    }));
  }

  const total = activeQuery.data?.count ?? 0;

  return {
    search,
    setSearch,
    options,
    total,
    hasMore: options.length < total,
    loadMore: () => setLimit((current) => current + PAGE_SIZE),
    isPending: activeQuery.isPending,
    isError: activeQuery.isError,
    isSuccess: activeQuery.isSuccess,
    isFetching: activeQuery.isFetching,
  };
}
