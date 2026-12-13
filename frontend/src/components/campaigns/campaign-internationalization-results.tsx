"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  LoaderCircle,
  Play,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { Button } from "@/components/buttons/button";
import { CampaignCalendar } from "@/components/campaigns/campaign-calendar";
import { CampaignGuardrailsPanel } from "@/components/campaigns/campaign-guardrails-panel";
import { Notice } from "@/components/setup/setup-ui";
import {
  useCampaignInternationalizationResults,
  useStartCampaignInternationalization,
} from "@/hooks/use-campaign-internationalization";
import { useCampaign } from "@/hooks/use-campaigns";
import { countriesLookupCountriesOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import { client } from "@/lib/api/client";
import { useQuery } from "@tanstack/react-query";

const STATUS_DETAILS = {
  pending: { label: "Queued", Icon: LoaderCircle, style: "text-ink-secondary" },
  running: { label: "Generating", Icon: LoaderCircle, style: "text-brand" },
  ready: { label: "Ready", Icon: CheckCircle2, style: "text-success" },
  failed: { label: "Needs attention", Icon: AlertCircle, style: "text-danger" },
} as const;

function dateOnly(value: string): string {
  return value.slice(0, 10);
}

export function CampaignInternationalizationResults({
  campaignId,
}: {
  campaignId: string;
}) {
  const searchParams = useSearchParams();
  const requestedCountryCode = searchParams.get("country");
  const [selectedCountryCode, setSelectedCountryCode] = useState<string | null>(
    requestedCountryCode,
  );
  const [prevRequestedCountry, setPrevRequestedCountry] = useState<string | null>(
    requestedCountryCode,
  );
  if (requestedCountryCode !== prevRequestedCountry) {
    setPrevRequestedCountry(requestedCountryCode);
    setSelectedCountryCode(requestedCountryCode);
  }
  const [generationError, setGenerationError] = useState<string | null>(null);
  const campaign = useCampaign(campaignId);
  const sourceCampaign = useCampaign(campaign.data?.source_campaign_id ?? undefined);
  const results = useCampaignInternationalizationResults(campaignId);
  const generation = useStartCampaignInternationalization();
  const countryLabels = useQuery({
    ...countriesLookupCountriesOptions({
      client,
      query: { codes: campaign.data?.target_country_codes ?? [] },
    }),
    enabled: Boolean(campaign.data?.target_country_codes?.length),
    staleTime: Infinity,
    retry: false,
  });

  async function startGeneration() {
    setGenerationError(null);
    try {
      await generation.startGeneration(campaignId);
    } catch {
      setGenerationError("Generation could not be started. Please try again.");
    }
  }

  if (campaign.isPending || results.isPending || sourceCampaign.isPending) {
    return (
      <p role="status" className="text-ink-secondary">
        Loading generated campaign data…
      </p>
    );
  }

  if (
    campaign.isError ||
    !campaign.data ||
    !campaign.data.source_campaign_id ||
    results.isError ||
    !sourceCampaign.data
  ) {
    return (
      <Notice tone="danger" title="Couldn’t load campaign results">
        <p className="text-sm text-ink-secondary">
          Try reloading this page. If the problem continues, the campaign may no longer be available.
        </p>
        <Button
          variant="secondary"
          onClick={() => {
            void campaign.refetch();
            void sourceCampaign.refetch();
            void results.refetch();
          }}
        >
          <RefreshCw size={16} aria-hidden="true" />
          Reload results
        </Button>
      </Notice>
    );
  }

  const countryResults = results.data.data;
  const targetCountryCodes = campaign.data.target_country_codes ?? [];
  const hasStarted = countryResults.length > 0;
  const selectedCountry =
    countryResults.find((item) => item.country_code === selectedCountryCode) ??
    countryResults[0];
  const readyCount = countryResults.filter((item) => item.status === "ready").length;
  const activeCount = countryResults.filter(
    (item) => item.status === "pending" || item.status === "running",
  ).length;
  const countryName = (code: string) =>
    countryLabels.data?.data.find((item) => item.alpha2_code === code)?.name ?? code;

  const selectedShorts = selectedCountry?.shorts ?? [];
  const generatedDates = selectedShorts.map((item) => dateOnly(item.source_date));
  const startDate =
    campaign.data.start_date ??
    sourceCampaign.data.start_date ??
    generatedDates.toSorted()[0] ??
    "";
  const endDate =
    campaign.data.end_date ??
    sourceCampaign.data.end_date ??
    generatedDates.toSorted().at(-1) ??
    "";

  if (!startDate || !endDate) {
    return (
      <Notice tone="danger" title="Campaign schedule unavailable">
        <p className="text-sm text-ink-secondary">
          This campaign needs a start and end date before its localized Shorts can be placed on the planner.
        </p>
      </Notice>
    );
  }

  return (
    <div className="mx-auto w-full max-w-5xl space-y-6">
      <header className="space-y-4">
        <Link
          href={`/dashboard/campaigns/${campaign.data.source_campaign_id}`}
          className="inline-flex items-center gap-2 text-sm font-medium text-ink-secondary hover:text-ink focus-visible:outline-2 focus-visible:outline-brand"
        >
          <ArrowLeft size={16} aria-hidden="true" />
          Source campaign
        </Link>
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div className="space-y-2">
            <p className="inline-flex items-center gap-2 text-sm font-semibold text-brand">
              <Sparkles size={16} aria-hidden="true" />
              Internationalized campaign
            </p>
            <h1 className="text-3xl font-semibold text-ink sm:text-4xl">
              {campaign.data.name}
            </h1>
            <p className="max-w-2xl text-sm leading-6 text-ink-secondary">
              Same campaign planner and schedule, with every Short adapted for the selected market.
            </p>
          </div>
          {hasStarted && (
            <div className="rounded-xl border border-border-subtle bg-surface-strong/35 px-4 py-3 text-sm">
              <span className="font-semibold text-ink">
              {readyCount} of {targetCountryCodes.length}
              </span>
              <span className="ml-1 text-ink-secondary">markets ready</span>
              {activeCount > 0 && (
                <span className="ml-2 text-brand">· {activeCount} in progress</span>
              )}
            </div>
          )}
        </div>
      </header>

      {!hasStarted ? (
        <section className="material-glass-featured rounded-2xl border border-border-subtle p-6 sm:p-8">
          <div className="mx-auto max-w-xl space-y-4 text-center">
            <span className="mx-auto grid size-12 place-items-center rounded-2xl bg-brand/10 text-brand">
              <Sparkles size={22} aria-hidden="true" />
            </span>
            <h2 className="text-xl font-semibold text-ink">
              Ready to generate local versions?
            </h2>
            <p className="text-sm leading-6 text-ink-secondary">
              Every Short in the source campaign will be localized and rendered for{" "}
              {targetCountryCodes.map(countryName).join(", ")}.
            </p>
            {generationError && (
              <p role="alert" className="text-sm text-danger">
                {generationError}
              </p>
            )}
            <Button onClick={startGeneration} disabled={generation.isStarting}>
              {generation.isStarting ? (
                <LoaderCircle size={16} className="animate-spin" aria-hidden="true" />
              ) : (
                <Play size={16} aria-hidden="true" />
              )}
              {generation.isStarting ? "Starting generation…" : "Generate country versions"}
            </Button>
          </div>
        </section>
      ) : (
        <>
          <section aria-label="Target market" className="space-y-3">
            <div className="flex flex-wrap gap-2" role="tablist" aria-label="Generated markets">
              {countryResults.map((item) => {
                const status = STATUS_DETAILS[item.status];
                const StatusIcon = status.Icon;
                const selected = item.country_code === (selectedCountry?.country_code ?? null);
                return (
                  <button
                    key={item.country_code}
                    type="button"
                    role="tab"
                    aria-selected={selected}
                    onClick={() => setSelectedCountryCode(item.country_code)}
                    className={`inline-flex min-h-11 items-center gap-2 rounded-xl border px-4 text-sm font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-brand ${selected ? "border-brand/50 bg-brand/10 text-ink" : "border-border-subtle text-ink-secondary hover:bg-surface-strong/60"}`}
                  >
                    <StatusIcon
                      size={15}
                      aria-hidden="true"
                      className={`${status.style} ${item.status === "running" ? "animate-spin" : ""}`}
                    />
                    {countryName(item.country_code)}
                    <span className="text-xs font-normal text-ink-muted">
                      {item.status === "ready" ? "Ready" : status.label}
                    </span>
                  </button>
                );
              })}
            </div>
            {selectedCountry?.status === "failed" && (
              <p role="status" className="text-sm text-danger">
                This market did not finish: {selectedCountry.error_message ?? "generation_failed"}
              </p>
            )}
            {selectedCountry?.status === "running" && selectedShorts.length === 0 && (
              <p role="status" className="text-sm text-ink-secondary">
                Preparing localized copy and Short renders for this market…
              </p>
            )}
          </section>

          {selectedCountry && (
            <>
              {(selectedCountry.headline || selectedCountry.body || selectedCountry.call_to_action) && (
                <details className="material-glass rounded-2xl border border-border-subtle p-4 sm:p-5">
                  <summary className="cursor-pointer font-semibold text-ink">
                    Localized campaign copy · {selectedCountry.target_language_name ?? selectedCountry.country_code}
                  </summary>
                  <div className="mt-4 grid gap-4 sm:grid-cols-3">
                    {selectedCountry.headline && (
                      <div>
                        <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">Headline</h2>
                        <p className="mt-1 text-sm font-medium text-ink">{selectedCountry.headline}</p>
                      </div>
                    )}
                    {selectedCountry.body && (
                      <div>
                        <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">Ad copy</h2>
                        <p className="mt-1 whitespace-pre-wrap text-sm leading-5 text-ink-secondary">{selectedCountry.body}</p>
                      </div>
                    )}
                    {selectedCountry.call_to_action && (
                      <div>
                        <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">Call to action</h2>
                        <p className="mt-1 text-sm font-medium text-ink">{selectedCountry.call_to_action}</p>
                      </div>
                    )}
                    {selectedCountry.rationale && (
                      <p className="text-xs leading-5 text-ink-muted sm:col-span-3">
                        {selectedCountry.rationale}
                      </p>
                    )}
                  </div>
                </details>
              )}
              <CampaignGuardrailsPanel
                campaignId={campaignId}
                countryResult={selectedCountry}
              />
              <CampaignCalendar
                campaignId={campaign.data.source_campaign_id}
                name={campaign.data.name}
                startDate={startDate}
                endDate={endDate}
              localizedShorts={selectedShorts}
                readOnly
              />
            </>
          )}
        </>
      )}
    </div>
  );
}
