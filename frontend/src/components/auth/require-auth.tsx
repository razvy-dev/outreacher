"use client";

import { redirect } from "next/navigation";
import type { ReactNode } from "react";
import { useCurrentUser } from "@/hooks/use-auth";
import { Button } from "@/components/buttons/button";

/** Presentation gate; the API still authorizes every protected request. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { query, isUnauthenticated } = useCurrentUser();
  if (isUnauthenticated) redirect("/login");
  if (query.isPending) {
    return (
      <p role="status" className="p-6">
        Loading your account…
      </p>
    );
  }
  if (query.isError) {
    return (
      <div className="space-y-4 p-6">
        <p role="alert">Unable to load your account. Please try again.</p>
        <Button
          onClick={() => void query.refetch()}
          disabled={query.isFetching}
        >
          {query.isFetching ? "Retrying…" : "Try again"}
        </Button>
      </div>
    );
  }
  return children;
}
