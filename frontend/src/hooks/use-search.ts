"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { client } from "@/lib/api/client";
import { searchSearchOptions } from "@/lib/api/generated/@tanstack/react-query.gen";

const SEARCH_DEBOUNCE_MS = 250;

/** Returns `value` once it stopped changing for `delayMs`. */
function useDebouncedValue(value: string, delayMs: number) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(timer);
  }, [value, delayMs]);
  return debounced;
}

/**
 * Typo-tolerant search over the organization's products and campaigns
 * (GET /search/, backed by Meilisearch).
 */
export function useSearch(query: string) {
  const debouncedQuery = useDebouncedValue(query.trim(), SEARCH_DEBOUNCE_MS);
  const result = useQuery({
    ...searchSearchOptions({
      client,
      query: { q: debouncedQuery, limit: 5 },
    }),
    enabled: debouncedQuery.length > 0,
    retry: false,
  });
  return {
    data: result.data,
    isError: result.isError,
    debouncedQuery,
    isPending: query.trim() !== debouncedQuery || result.isFetching,
  };
}
