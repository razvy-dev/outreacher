"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowUpRight, CalendarDays, Globe, Megaphone, Plus } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { useCurrentUser, useLogout } from "@/hooks/use-auth";
import { useCampaigns } from "@/hooks/use-campaigns";
import type { CampaignPublic } from "@/lib/api/generated/types.gen";

const RECENT_CAMPAIGNS_LIMIT = 6;

function formatDate(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function formatCampaignWindow(campaign: CampaignPublic): string | null {
  if (campaign.start_date && campaign.end_date) {
    return `${formatDate(campaign.start_date)} – ${formatDate(campaign.end_date)}`;
  }
  if (campaign.start_date) return `Starts ${formatDate(campaign.start_date)}`;
  if (campaign.end_date) return `Ends ${formatDate(campaign.end_date)}`;
  return null;
}

export default function DashboardPage() {
  const { user } = useCurrentUser();
  const logout = useLogout();
  const campaigns = useCampaigns();
  const router = useRouter();
  const recentCampaigns = campaigns.data?.slice(0, RECENT_CAMPAIGNS_LIMIT) ?? [];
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
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-3xl font-semibold">Dashboard</h1>
        <p className="text-ink-secondary">Signed in as {user?.email}.</p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Link
          href="/dashboard/chat"
          className="ui-button ui-button-primary"
        >
          Organization chat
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

      <section
        aria-labelledby="recent-campaigns-heading"
        className="space-y-4 pt-2"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <h2
              id="recent-campaigns-heading"
              className="text-xl font-semibold text-ink"
            >
              Recent campaigns
            </h2>
            <p className="text-sm text-ink-secondary">
              Jump back into your latest generated campaigns.
            </p>
          </div>
          <Link
            href="/dashboard/campaigns/new"
            className="ui-button ui-button-secondary"
          >
            <Plus
              size={16}
              aria-hidden="true"
            />
            <span>New campaign</span>
          </Link>
        </div>

        {campaigns.isLoading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 3 }).map((_, index) => (
              <div
                key={index}
                className="material-glass h-32 animate-pulse rounded-2xl border border-border-subtle p-5"
              />
            ))}
          </div>
        ) : campaigns.isError ? (
          <div className="material-glass rounded-2xl border border-border-subtle p-5">
            <p className="text-sm text-danger">
              Couldn&apos;t load recent campaigns.
            </p>
          </div>
        ) : recentCampaigns.length === 0 ? (
          <div className="material-glass flex flex-col items-start gap-3 rounded-2xl border border-border-subtle p-6">
            <p className="text-sm text-ink-secondary">
              No campaigns generated yet. Create your first campaign to see it
              here.
            </p>
            <Link
              href="/dashboard/campaigns/new"
              className="ui-button ui-button-primary"
            >
              Create campaign
            </Link>
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {recentCampaigns.map((campaign) => {
              const windowLabel = formatCampaignWindow(campaign);
              const countries = campaign.target_country_codes ?? [];
              return (
                <Link
                  key={campaign.id}
                  href={`/dashboard/campaigns/${campaign.id}`}
                  className="material-glass group flex flex-col justify-between gap-4 rounded-2xl border border-border-subtle p-5 transition-colors hover:border-brand/60 focus-visible:outline-2 focus-visible:outline-brand"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex min-w-0 items-center gap-2.5">
                      <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-surface-strong/70 text-brand">
                        <Megaphone
                          size={18}
                          aria-hidden="true"
                        />
                      </span>
                      <div className="min-w-0">
                        <h3 className="truncate text-base font-semibold text-ink transition-colors group-hover:text-brand">
                          {campaign.name}
                        </h3>
                        <p className="text-xs text-ink-muted">
                          Updated {formatDate(campaign.updated_at)}
                        </p>
                      </div>
                    </div>
                    <ArrowUpRight
                      size={18}
                      aria-hidden="true"
                      className="shrink-0 text-ink-muted transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-brand"
                    />
                  </div>

                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-ink-secondary">
                    {countries.length > 0 && (
                      <span className="inline-flex items-center gap-1.5">
                        <Globe
                          size={14}
                          aria-hidden="true"
                          className="text-ink-muted"
                        />
                        <span>{countries.join(", ")}</span>
                      </span>
                    )}
                    {windowLabel && (
                      <span className="inline-flex items-center gap-1.5">
                        <CalendarDays
                          size={14}
                          aria-hidden="true"
                          className="text-ink-muted"
                        />
                        <span>{windowLabel}</span>
                      </span>
                    )}
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
