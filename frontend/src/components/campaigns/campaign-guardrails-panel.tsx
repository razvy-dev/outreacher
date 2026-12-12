"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { Button } from "@/components/buttons/button";
import { client } from "@/lib/api/client";
import {
  campaignsGetCampaignInternationalizationResultsQueryKey,
  campaignsReviewCountryGuardrailsMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { CampaignCountryGenerationPublic } from "@/lib/api/generated/types.gen";

const STATUS_BADGE: Record<
  string,
  { label: string; className: string }
> = {
  clear: {
    label: "Clear",
    className: "border-success/40 bg-success/10 text-success",
  },
  review_required: {
    label: "Needs review",
    className: "border-warning/40 bg-warning/10 text-warning",
  },
  blocked: {
    label: "Blocked",
    className: "border-danger/40 bg-danger/10 text-danger",
  },
  conflict_detected: {
    label: "Conflict detected",
    className: "border-danger/40 bg-danger/10 text-danger",
  },
  unknown: {
    label: "Unknown",
    className: "border-border-subtle bg-surface-strong/40 text-ink-muted",
  },
};

export function CampaignGuardrailsPanel({
  campaignId,
  countryResult,
}: {
  campaignId: string;
  countryResult: CampaignCountryGenerationPublic;
}) {
  const [rationale, setRationale] = useState("");
  const [reviewError, setReviewError] = useState<string | null>(null);
  const queryClient = useQueryClient();

  const reviewMutation = useMutation({
    ...campaignsReviewCountryGuardrailsMutation({ client }),
    onSuccess: async () => {
      setRationale("");
      setReviewError(null);
      await queryClient.invalidateQueries({
        queryKey: campaignsGetCampaignInternationalizationResultsQueryKey({
          path: { campaign_id: campaignId },
        }),
      });
    },
    onError: () => {
      setReviewError("Could not save guardrail review decision. Check rationale and try again.");
    },
  });

  const cultural = countryResult.cultural_risk;
  const culturalFindings = cultural?.findings ?? [];
  const calendar = countryResult.calendar_fit;
  const calendarSignals = calendar?.signals ?? [];
  const calendarAlternatives = calendar?.alternative_windows ?? [];
  const overall = STATUS_BADGE[countryResult.guardrail_status ?? "unknown"] ?? STATUS_BADGE.unknown;
  const canReview = Boolean(
    countryResult.guardrail_artifact_id && countryResult.guardrail_artifact_hash,
  );

  function submitReview(
    gate: "cultural_guardrail" | "calendar_guardrail",
    decision: "approved" | "overridden",
  ) {
    if (!countryResult.guardrail_artifact_id || !countryResult.guardrail_artifact_hash) {
      return;
    }
    if (decision === "overridden" && !rationale.trim()) {
      setReviewError("Please provide a rationale when overriding a guardrail.");
      return;
    }
    setReviewError(null);
    reviewMutation.mutate({
      path: {
        campaign_id: campaignId,
        country_code: countryResult.country_code,
      },
      body: {
        artifact_id: countryResult.guardrail_artifact_id,
        artifact_hash: countryResult.guardrail_artifact_hash,
        gate,
        decision,
        rationale: rationale.trim() || null,
      },
    });
  }

  return (
    <section
      aria-label="Cultural and calendar guardrails"
      className="material-glass rounded-2xl border border-border-subtle p-4 sm:p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {countryResult.guardrail_status === "clear" ? (
            <ShieldCheck size={18} className="text-success" aria-hidden="true" />
          ) : (
            <ShieldAlert size={18} className="text-warning" aria-hidden="true" />
          )}
          <h2 className="font-semibold text-ink">
            Cultural &amp; Calendar Guardrails · {countryResult.country_code}
          </h2>
        </div>
        <span
          className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${overall.className}`}
        >
          {overall.label}
        </span>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-3 rounded-xl border border-border-subtle bg-surface-strong/20 p-3.5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink">Cultural risk findings</h3>
            <span className="text-xs text-ink-muted">
              Status: {cultural?.status ?? "unknown"}
            </span>
          </div>
          {culturalFindings.length === 0 ? (
            <p className="text-xs text-ink-secondary">
              {cultural?.unknowns?.[0] ?? "No cultural risk candidates detected."}
            </p>
          ) : (
            <ul className="space-y-2.5">
              {culturalFindings.map((finding) => (
                <li
                  key={finding.finding_id}
                  className="rounded-lg border border-border-subtle bg-surface/60 p-3 text-xs space-y-1.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-1">
                    <span className="font-semibold text-ink">
                      &ldquo;{finding.target_excerpt}&rdquo;
                    </span>
                    <span className="rounded bg-surface-strong px-1.5 py-0.5 text-[11px] font-medium text-ink-secondary">
                      {finding.severity} · {finding.status} · {finding.confidence} conf.
                    </span>
                  </div>
                  <p className="text-ink-secondary">{finding.explanation}</p>
                  <p className="text-ink-muted">
                    Category: {finding.category} · Context: {finding.context_classification} ·
                    Recommendation: <span className="font-medium text-ink">{finding.recommendation}</span>
                    {finding.suggested_alternative ? ` (${finding.suggested_alternative})` : ""}
                  </p>
                  {(finding.unknowns?.length ?? 0) > 0 && (
                    <p className="text-warning">{finding.unknowns?.join(" ")}</p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="space-y-3 rounded-xl border border-border-subtle bg-surface-strong/20 p-3.5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="inline-flex items-center gap-1.5 text-sm font-semibold text-ink">
              <Calendar size={14} aria-hidden="true" />
              Calendar &amp; audience availability
            </h3>
            <span className="text-xs text-ink-muted">
              Status: {calendar?.status ?? "unknown"}
            </span>
          </div>
          {calendarSignals.length === 0 ? (
            <p className="text-xs text-ink-secondary">
              {calendar?.unknowns?.[0] ?? "No overlapping public or school holidays found."}
            </p>
          ) : (
            <ul className="space-y-2.5">
              {calendarSignals.map((signal) => (
                <li
                  key={signal.signal_id}
                  className="rounded-lg border border-border-subtle bg-surface/60 p-3 text-xs space-y-1.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-1">
                    <span className="font-semibold text-ink">{signal.title}</span>
                    <span className="rounded bg-surface-strong px-1.5 py-0.5 text-[11px] font-medium text-ink-secondary">
                      {signal.signal_type} · {signal.scope}
                    </span>
                  </div>
                  <p className="text-ink-secondary">{signal.explanation}</p>
                  <p className="text-ink-muted">
                    Dates: {signal.start_date ?? "?"} – {signal.end_date ?? "?"} · Audience:{" "}
                    {signal.relevant_audience} · Confidence: {signal.confidence}
                  </p>
                  {(signal.source_urls?.length ?? 0) > 0 && (
                    <a
                      href={signal.source_urls?.[0]}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-block text-brand underline"
                    >
                      Source record
                    </a>
                  )}
                </li>
              ))}
            </ul>
          )}
          {calendarAlternatives.length > 0 && (
            <p className="text-xs text-ink-secondary">
              <span className="font-semibold text-ink">Suggested alternative windows: </span>
              {calendarAlternatives.join(", ")}
            </p>
          )}
        </div>
      </div>

      {canReview && (
        <div className="space-y-3 border-t border-border-subtle pt-3">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <input
              type="text"
              value={rationale}
              onChange={(event) => setRationale(event.target.value)}
              placeholder="Review or override rationale (required for override)…"
              className="h-10 flex-1 rounded-xl border border-border-subtle bg-surface px-3 text-sm text-ink placeholder:text-ink-muted focus-visible:outline-2 focus-visible:outline-brand"
            />
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                disabled={reviewMutation.isPending}
                onClick={() => submitReview("cultural_guardrail", "approved")}
              >
                <CheckCircle2 size={15} aria-hidden="true" />
                Approve
              </Button>
              <Button
                variant="secondary"
                disabled={reviewMutation.isPending}
                onClick={() => submitReview("cultural_guardrail", "overridden")}
              >
                <AlertTriangle size={15} aria-hidden="true" />
                Override cultural
              </Button>
              <Button
                variant="secondary"
                disabled={reviewMutation.isPending}
                onClick={() => submitReview("calendar_guardrail", "overridden")}
              >
                Override calendar
              </Button>
            </div>
          </div>
          {reviewError && (
            <p role="alert" className="text-xs text-danger">
              {reviewError}
            </p>
          )}
          {countryResult.guardrail_approvals && countryResult.guardrail_approvals.length > 0 && (
            <ul className="space-y-1 text-xs text-ink-muted">
              {countryResult.guardrail_approvals.map((app) => (
                <li key={app.approval_id}>
                  [{app.gate}] <span className="font-semibold text-ink">{app.decision}</span>
                  {app.rationale ? ` — ${app.rationale}` : ""}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
