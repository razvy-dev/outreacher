"use client";

import {
  environmentManager,
  MutationCache,
  QueryCache,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import { type ReactNode } from "react";
import { useRouter } from "next/navigation";

import { ApiError } from "@/lib/api/api-error";

function shouldRetry(failureCount: number, error: unknown) {
  if (error instanceof ApiError && error.status && error.status < 500) {
    return false;
  }

  return failureCount < 3;
}

function isUnauthorized(error: unknown) {
  return error instanceof ApiError && error.status === 401;
}

function makeQueryClient(onUnauthorized: () => void) {
  return new QueryClient({
    queryCache: new QueryCache({
      onError: (error, query) => {
        if (
          !environmentManager.isServer() &&
          isUnauthorized(error) &&
          !query.meta?.suppressUnauthorizedRedirect
        ) {
          onUnauthorized();
        }
      },
    }),
    mutationCache: new MutationCache({
      onError: (error, _variables, _context, mutation) => {
        if (
          !environmentManager.isServer() &&
          isUnauthorized(error) &&
          !mutation.meta?.suppressUnauthorizedRedirect
        ) {
          onUnauthorized();
        }
      },
    }),
    defaultOptions: {
      queries: {
        retry: shouldRetry,
        retryDelay: (attemptIndex) =>
          Math.min(1_000 * 2 ** attemptIndex, 30_000),
        staleTime: 30_000,
      },
      mutations: { retry: false },
    },
  });
}

let browserQueryClient: QueryClient | undefined;

function getQueryClient(onUnauthorized: () => void) {
  if (environmentManager.isServer()) {
    return makeQueryClient(onUnauthorized);
  }

  browserQueryClient ??= makeQueryClient(onUnauthorized);
  return browserQueryClient;
}

type QueryProviderProps = {
  children: ReactNode;
};

export function QueryProvider({ children }: QueryProviderProps) {
  const router = useRouter();
  const queryClient = getQueryClient(() => {
    queryClient.clear();
    router.replace("/login");
  });
  return (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}
