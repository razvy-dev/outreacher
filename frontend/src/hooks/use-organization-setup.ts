"use client";

import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import {
  countriesReadCountriesOptions,
  countriesSearchCountriesOptions,
  industriesReadIndustriesOptions,
  industriesSearchIndustriesOptions,
  languagesReadLanguagesOptions,
  languagesSearchLanguagesOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { debounce } from "@/utils/debounce";

const PAGE_SIZE = 50;
const SEARCH_DEBOUNCE_MS = 250;

export type SetupResource = "industries" | "countries" | "languages";

export type SetupOption = {
  code: string;
  label: string;
};

type UseOrganizationSetupOptions = {
  enabled: boolean;
  resource?: SetupResource;
};

/** Every API interaction needed by the organization setup form. */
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

  let activeQuery;
  let options: SetupOption[];

  if (resource === "countries") {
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
