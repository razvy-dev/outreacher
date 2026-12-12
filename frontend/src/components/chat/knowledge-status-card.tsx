"use client";

import {
  AlertTriangle,
  CheckCircle2,
  Database,
  RefreshCw,
} from "lucide-react";
import { Button } from "@/components/buttons/button";
import { Input } from "@/components/inputs/input";
import { ApiError } from "@/lib/api/api-error";
import type { OrganizationKnowledgeStatus } from "@/lib/api/generated/types.gen";

type KnowledgeStatusCardProps = {
  status: OrganizationKnowledgeStatus | undefined;
  isLoading: boolean;
  isRefreshing: boolean;
  refreshError: unknown;
  autoRefresh: boolean;
  onAutoRefreshChange: (enabled: boolean) => void;
  onRefresh: () => void;
};

function getStatusBadge(status: OrganizationKnowledgeStatus | undefined) {
  if (!status || status.status === "missing" || status.passage_count === 0) {
    return {
      label: "Needs sync",
      toneClass:
        "border-brand/45 bg-brand/15 text-brand",
      Icon: AlertTriangle,
    };
  }
  if (status.index_stale || status.status !== "ready") {
    return {
      label: "Updates pending",
      toneClass:
        "border-brand/45 bg-brand/15 text-brand",
      Icon: AlertTriangle,
    };
  }
  return {
    label: "Indexed & fresh",
    toneClass:
      "border-success/45 bg-success/15 text-success",
    Icon: CheckCircle2,
  };
}

function formatErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "Unable to refresh knowledge index right now.";
}

export function KnowledgeStatusCard({
  status,
  isLoading,
  isRefreshing,
  refreshError,
  autoRefresh,
  onAutoRefreshChange,
  onRefresh,
}: KnowledgeStatusCardProps) {
  const badge = getStatusBadge(status);
  const BadgeIcon = badge.Icon;

  return (
    <section
      aria-label="Organization knowledge index"
      className="material-glass space-y-4 rounded-2xl border border-border-subtle p-4"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-brand/35 bg-surface-raised text-brand">
            <Database
              size={17}
              aria-hidden="true"
            />
          </span>
          <div>
            <h2 className="text-sm font-semibold text-ink">Knowledge RAG</h2>
            <p className="text-xs text-ink-muted">MCP · OpenAI Embeddings</p>
          </div>
        </div>

        <span
          className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold whitespace-nowrap ${badge.toneClass}`}
        >
          <BadgeIcon
            size={13}
            aria-hidden="true"
          />
          <span>{isLoading ? "Checking…" : badge.label}</span>
        </span>
      </div>

      <dl
        data-numeric
        className="grid grid-cols-3 gap-2 rounded-xl border border-border-subtle/80 bg-surface/75 p-2.5 text-center"
      >
        <div>
          <dt className="text-[11px] font-medium text-ink-muted">Sources</dt>
          <dd className="mt-0.5 text-sm font-semibold text-ink">
            {status ? status.source_count : "—"}
          </dd>
        </div>
        <div className="border-x border-border-subtle/70">
          <dt className="text-[11px] font-medium text-ink-muted">Passages</dt>
          <dd className="mt-0.5 text-sm font-semibold text-ink">
            {status ? status.passage_count : "—"}
          </dd>
        </div>
        <div>
          <dt className="text-[11px] font-medium text-ink-muted">Revision</dt>
          <dd className="mt-0.5 text-sm font-semibold text-ink">
            {status ? `v${status.revision}` : "—"}
          </dd>
        </div>
      </dl>

      <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-border-subtle/70 bg-surface/55 px-3 py-2.5 text-xs text-ink-secondary transition-colors hover:border-brand/45">
        <Input
          type="checkbox"
          checked={autoRefresh}
          onChange={(event) => onAutoRefreshChange(event.target.checked)}
          className="mt-0.5"
        />
        <span>
          <strong className="block font-semibold text-ink">
            Auto-sync before asking
          </strong>
          Rebuilds embeddings automatically if profile, brand, ICP, or products
          changed.
        </span>
      </label>

      {refreshError ? (
        <p
          role="alert"
          className="rounded-xl border border-danger/45 bg-danger/10 px-3 py-2 text-xs text-danger"
        >
          {formatErrorMessage(refreshError)}
        </p>
      ) : null}

      <Button
        variant="secondary"
        onClick={onRefresh}
        disabled={isRefreshing || isLoading}
        className="w-full gap-2 text-xs"
      >
        <RefreshCw
          size={15}
          aria-hidden="true"
          className={isRefreshing ? "animate-spin" : ""}
        />
        <span>{isRefreshing ? "Syncing embeddings…" : "Sync index now"}</span>
      </Button>
    </section>
  );
}
