"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCurrentUser, useLogout } from "@/hooks/use-auth";
import { Button } from "@/components/buttons/button";

export default function DashboardPage() {
  const { user } = useCurrentUser();
  const logout = useLogout();
  const router = useRouter();
  const onSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    try {
      await logout.mutateAsync({});
      router.replace("/login");
    } catch {
      // Mutation state renders the error without losing the current session.
    }
  };

  return (
    <main className="material-canvas min-h-dvh p-6 sm:p-10">
      <div className="mx-auto max-w-4xl space-y-6">
        <h1 className="text-3xl font-semibold">Your account</h1>
        <p className="text-ink-secondary">Signed in as {user?.email}.</p>
        <div className="flex flex-wrap items-center gap-3">
          <Link
            href="/dashboard/chat"
            className="ui-button ui-button-primary"
          >
            Organization RAG chat
          </Link>
          <Link
            href="/dashboard/product/add"
            className="ui-button ui-button-secondary"
          >
            Add product
          </Link>
          <form onSubmit={onSubmit}>
            <Button
              type="submit"
              variant="secondary"
              disabled={logout.isPending}
            >
              {logout.isPending ? "Signing out…" : "Sign out"}
            </Button>
          </form>
        </div>
        {logout.isError && (
          <p role="alert">Unable to sign out. Please try again.</p>
        )}
      </div>
    </main>
  );
}
