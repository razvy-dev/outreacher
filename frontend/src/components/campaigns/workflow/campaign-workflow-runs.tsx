"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw, ShieldCheck } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { client } from "@/lib/api/client";
import { countriesLookupCountriesOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { CampaignWorkflowRunSummary } from "@/lib/api/generated/types.gen";
import { useCampaignWorkflowRuns } from "@/hooks/use-campaign-workflow";
import { WorkflowRunDetail } from "@/components/campaigns/workflow/workflow-run-detail";
import {
  LoadingLine,
  StatusBadge,
  Tag,
} from "@/components/campaigns/workflow/workflow-ui";
import {
  GATE_LABELS,
  formatDateTime,
  type WorkflowGate,
} from "@/components/campaigns/workflow/workflow-utils";

function PendingBadge({ run }: { run: CampaignWorkflowRunSummary }) {
  if (run.pending_gates.length === 0) return null;
  const rejected = run.pending_gates.some(
    (gate) => gate.latest_decision === "rejected",
  );
  const label = run.pending_gates
    .map((gate) => GATE_LABELS[gate.gate as WorkflowGate] ?? gate.gate)
    .join(", ");
  return (
    <Tag tone={rejected ? "danger" : "brand"}>
      <span className="sr-only">Pending: </span>
      {rejected ? "Rejected, needs decision" : `${run.pending_gates.length} to review`}
      <span className="sr-only"> ({label})</span>
    </Tag>
  );
}

function RunButton({
  run,
  selected,
  countryName,
  onSelect,
}: {
  run: CampaignWorkflowRunSummary;
  selected: boolean;
  countryName: string;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={selected}
      onClick={onSelect}
      className={`flex min-h-11 w-full cursor-pointer flex-col gap-1.5 rounded-xl border px-4 py-3 text-left transition-colors focus-visible:outline-2 focus-visible:outline-brand sm:w-auto ${selected ? "border-brand/50 bg-brand/10" : "border-border-subtle hover:bg-surface-strong/60"}`}
    >
      <span className="flex flex-wrap items-center gap-2">
        <span className="font-semibold text-ink">{countryName}</span>
        <span className="font-mono text-xs text-ink-muted">
          {run.country_code}
        </span>
      </span>
      <span className="flex flex-wrap items-center gap-2">
        <StatusBadge status={run.status} />
        <PendingBadge run={run} />
      </span>
      <span className="text-xs text-ink-muted">
        Started {formatDateTime(run.started_at)}
      </span>
    </button>
  );
}

/** Campaign workflow runs: pick a run to review its stages, gates and export. */
export function CampaignWorkflowRuns({ campaignId }: { campaignId: string }) {
  const runs = useCampaignWorkflowRuns(campaignId);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const countryCodes = [
    ...new Set(runs.data?.data.map((run) => run.country_code) ?? []),
  ];
  const countryLabels = useQuery({
    ...countriesLookupCountriesOptions({
      client,
      query: { codes: countryCodes },
    }),
    enabled: countryCodes.length > 0,
    staleTime: Infinity,
    retry: false,
  });
  const countryName = (code: string) =>
    countryLabels.data?.data.find((item) => item.alpha2_code === code)?.name ??
    code;

  const runList = runs.data?.data ?? [];
  const selectedRun =
    runList.find((run) => run.id === selectedRunId) ?? runList[0];

  return (
    <section
      aria-labelledby="campaign-workflow-runs-heading"
      className="mx-auto w-full max-w-5xl space-y-6"
    >
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <p className="inline-flex items-center gap-2 text-sm font-semibold text-brand">
            <ShieldCheck
              size={16}
              aria-hidden="true"
            />
            Generation review
          </p>
          <h2
            id="campaign-workflow-runs-heading"
            className="text-2xl font-semibold text-ink"
          >
            Workflow runs
          </h2>
          <p className="max-w-2xl text-sm text-ink-secondary">
            Every stage of each market&apos;s generation, the exact outputs it
            stored, and the human approvals that gate delivery.
          </p>
        </div>
      </header>

      {runs.isPending ? (
        <LoadingLine>Loading workflow runs…</LoadingLine>
      ) : runs.isError ? (
        <div
          role="alert"
          className="material-glass space-y-3 rounded-2xl border border-border-subtle p-5"
        >
          <p className="text-sm text-danger">Workflow runs could not be loaded.</p>
          <Button
            variant="secondary"
            onClick={() => void runs.refetch()}
          >
            <RefreshCw
              size={16}
              aria-hidden="true"
            />
            Retry
          </Button>
        </div>
      ) : runList.length === 0 || !selectedRun ? (
        <p className="material-glass rounded-2xl border border-border-subtle p-5 text-sm text-ink-muted">
          No workflow runs for this campaign yet. Runs appear here once a
          market generation starts.
        </p>
      ) : (
        <>
          <div
            role="tablist"
            aria-label="Workflow runs by market"
            className="flex flex-col gap-2 sm:flex-row sm:flex-wrap"
          >
            {runList.map((run) => (
              <RunButton
                key={run.id}
                run={run}
                selected={run.id === selectedRun.id}
                countryName={countryName(run.country_code)}
                onSelect={() => setSelectedRunId(run.id)}
              />
            ))}
          </div>
          <div role="tabpanel">
            <WorkflowRunDetail
              key={selectedRun.id}
              runId={selectedRun.id}
              countryName={countryName(selectedRun.country_code)}
            />
          </div>
        </>
      )}
    </section>
  );
}
