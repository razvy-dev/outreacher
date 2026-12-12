"use client";

import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Meta } from "@/components/campaigns/workflow/workflow-ui";

type SnapshotBlocker = {
  code?: string;
  field?: string | null;
  message?: string;
};

function asBlockers(value: unknown): SnapshotBlocker[] {
  return Array.isArray(value)
    ? value.filter(
        (item): item is SnapshotBlocker =>
          Boolean(item) && typeof item === "object",
      )
    : [];
}

function count(value: unknown): number {
  return Array.isArray(value) ? value.length : 0;
}

function text(value: unknown): string {
  return typeof value === "string" && value ? value : "Not provided";
}

/** N01 snapshot headline: ready/blocked, every blocker, and frozen inputs. */
export function SnapshotSummary({
  payload,
}: {
  payload: Record<string, unknown>;
}) {
  const blocked = payload.status === "blocked";
  const blockers = asBlockers(payload.blockers);
  const inputVersion = payload.input_version as
    | { version?: number }
    | null
    | undefined;

  return (
    <div className="space-y-4">
      <div
        role={blocked ? "alert" : "status"}
        className={`rounded-xl border p-4 ${blocked ? "border-danger/40 bg-danger/5" : "border-success/40 bg-success/5"}`}
      >
        <p
          className={`flex items-center gap-2 font-semibold ${blocked ? "text-danger" : "text-success"}`}
        >
          {blocked ? (
            <AlertCircle
              size={18}
              aria-hidden="true"
            />
          ) : (
            <CheckCircle2
              size={18}
              aria-hidden="true"
            />
          )}
          {blocked
            ? `Snapshot blocked by ${blockers.length} issue${blockers.length === 1 ? "" : "s"}`
            : "Snapshot ready — inputs frozen for this run"}
        </p>
        {blockers.length > 0 && (
          <ul className="mt-3 space-y-2">
            {blockers.map((blocker, index) => (
              <li
                key={`${blocker.code}-${index}`}
                className="text-sm"
              >
                <code className="font-mono text-xs font-semibold text-danger">
                  {blocker.code ?? "unknown"}
                </code>
                {blocker.field && (
                  <span className="ml-2 text-xs text-ink-muted">
                    field: {blocker.field}
                  </span>
                )}
                {blocker.message && (
                  <p className="mt-0.5 text-ink-secondary">{blocker.message}</p>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Meta label="Objective">{text(payload.objective)}</Meta>
        <Meta label="Source → target">
          {text(payload.source_country_code)} →{" "}
          {text(payload.target_country_code)}
        </Meta>
        <Meta label="Target language">{text(payload.target_language_code)}</Meta>
        <Meta label="Input version">
          {inputVersion?.version ? `v${inputVersion.version}` : "Not provided"}
        </Meta>
        <Meta label="Products frozen">{count(payload.products)}</Meta>
        <Meta label="Assets frozen">{count(payload.assets)}</Meta>
        <Meta label="Organization profile">
          {payload.organization_profile ? "Frozen" : "Missing"}
        </Meta>
      </dl>
    </div>
  );
}
