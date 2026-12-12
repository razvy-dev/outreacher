"use client";

import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import {
  industriesReadIndustriesOptions,
  industriesSearchIndustriesOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { debounce } from "@/utils/debounce";

const PAGE_SIZE = 50;
const SEARCH_DEBOUNCE_MS = 250;

/** Every API interaction needed by the organization setup form. */
export function useOrganizationSetup({ enabled }: { enabled: boolean }) {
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

  const listQuery = useQuery({
    ...industriesReadIndustriesOptions({
      client,
      query: { limit },
    }),
    enabled: enabled && !isSearching,
    placeholderData: (previous) => previous,
  });

  const searchQuery = useQuery({
    ...industriesSearchIndustriesOptions({
      client,
      query: { q: debouncedSearch, limit },
    }),
    enabled: enabled && isSearching,
    placeholderData: (previous) => previous,
  });

  const activeQuery = isSearching ? searchQuery : listQuery;
  const industries = activeQuery.data?.data ?? [];
  const total = activeQuery.data?.count ?? 0;

  return {
    search,
    setSearch,
    industries,
    total,
    hasMore: industries.length < total,
    loadMore: () => setLimit((current) => current + PAGE_SIZE),
    isPending: activeQuery.isPending,
    isError: activeQuery.isError,
    isSuccess: activeQuery.isSuccess,
    isFetching: activeQuery.isFetching,
  };
}
