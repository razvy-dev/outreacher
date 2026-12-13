"use client";

import { useState } from "react";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Textarea } from "@/components/inputs/input";
import {
  blockedMessage,
  describeActionError,
  isUnavailableCode,
  jobErrorMessage,
} from "@/components/campaigns/workflow/creators/creator-analogs-utils";
import {
  Notice,
  StepHeading,
} from "@/components/campaigns/workflow/creators/notice";
import { OutreachDraftEditor } from "@/components/campaigns/workflow/creators/outreach-draft-editor";
import {
  EmptyLine,
  LoadingLine,
  WarningList,
} from "@/components/campaigns/workflow/workflow-ui";
import { useGenerateOutreachDrafts } from "@/hooks/use-creator-analogs";
import type { CreatorAnalogsOverview } from "@/lib/api/generated/types.gen";

const MAX_SELECTED = 6;

function orNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
}

type OutreachDraftsPanelProps = {
  runId: string;
  overview: CreatorAnalogsOverview;
  selectedIds: ReadonlySet<string>;
};

/** Step 3: generate and review outreach drafts. Nothing is ever sent. */
export function OutreachDraftsPanel({
  runId,
  overview,
  selectedIds,
}: OutreachDraftsPanelProps) {
  const generation = useGenerateOutreachDrafts(runId);
  const [deliverables, setDeliverables] = useState("");
  const [terms, setTerms] = useState("");
  const [regenerate, setRegenerate] = useState(false);
  const { gates, jobs } = overview;
  const candidates = overview.candidates ?? null;
  const drafts = overview.outreach_drafts ?? null;
  const running =
    jobs.outreach_drafts.status === "running" || generation.isPending;
  const failed = jobs.outreach_drafts.status === "failed" && !running;
  const headingId = `creators-${runId}-step-3`;

  const selectable = (candidates?.payload.candidates ?? []).filter(
    (item) => selectedIds.has(item.candidate_id) && item.dismissed !== true,
  );
  const tooMany = selectable.length > MAX_SELECTED;
  const canGenerate =
    gates.drafts_allowed &&
    candidates !== null &&
    !candidates.stale &&
    selectable.length > 0 &&
    !tooMany &&
    !running;
  const staleIds = new Set(drafts?.stale_draft_ids ?? []);
  const warnings = [...new Set(drafts?.payload.warnings ?? [])];
  const locked = !gates.drafts_allowed && drafts === null && !running;

  function generate() {
    if (candidates === null) return;
    generation.generate({
      expected_candidates_artifact_id: candidates.artifact_id,
      candidate_ids: selectable.map((item) => item.candidate_id),
      requested_deliverables: orNull(deliverables),
      usage_rights_terms: orNull(terms),
      regenerate,
    });
  }

  return (
    <section
      aria-labelledby={headingId}
      className="space-y-4"
    >
      <StepHeading
        id={headingId}
        step={3}
        title="Outreach drafts"
      />
      <Notice
        tone="info"
        title="Drafts are not sent"
      >
        <p>{overview.review_note}</p>
      </Notice>

      {locked ? (
        <EmptyLine>{blockedMessage(gates.drafts_blocked_code)}</EmptyLine>
      ) : (
        <div className="space-y-4">
          <div className="space-y-3">
            <div className="text-sm">
              <p className="font-medium text-ink-secondary">
                Selected for drafts (
                <span
                  className="font-mono"
                  data-numeric
                >
                  {selectable.length}
                </span>
                )
              </p>
              {selectable.length === 0 ? (
                <p className="text-ink-muted">
                  Select candidates in step 2 to write drafts for them.
                </p>
              ) : (
                <ul className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-ink">
                  {selectable.map((item) => (
                    <li key={item.candidate_id}>{item.name}</li>
                  ))}
                </ul>
              )}
              {tooMany && (
                <p
                  role="alert"
                  className="mt-1 text-danger"
                >
                  Select up to {MAX_SELECTED}.
                </p>
              )}
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1">
                <Field
                  label="Deliverables to ask about"
                  htmlFor={`drafts-${runId}-deliverables`}
                >
                  <Textarea
                    id={`drafts-${runId}-deliverables`}
                    rows={2}
                    maxLength={1000}
                    value={deliverables}
                    disabled={running}
                    onChange={(event) => setDeliverables(event.target.value)}
                  />
                </Field>
                <p className="text-xs text-ink-muted">
                  Terms to be confirmed with the creator; nothing is presumed.
                </p>
              </div>
              <div className="space-y-1">
                <Field
                  label="Usage-rights terms to discuss"
                  htmlFor={`drafts-${runId}-terms`}
                >
                  <Textarea
                    id={`drafts-${runId}-terms`}
                    rows={2}
                    maxLength={1000}
                    value={terms}
                    disabled={running}
                    onChange={(event) => setTerms(event.target.value)}
                  />
                </Field>
                <p className="text-xs text-ink-muted">
                  Terms to be confirmed with the creator; nothing is presumed.
                </p>
              </div>
            </div>

            <div className="space-y-1">
              <label className="inline-flex min-h-8 cursor-pointer items-center gap-2 text-sm text-ink">
                <input
                  type="checkbox"
                  checked={regenerate}
                  disabled={running}
                  onChange={(event) => setRegenerate(event.target.checked)}
                  className="size-4 accent-brand focus-visible:outline-2 focus-visible:outline-brand"
                />
                Regenerate existing drafts
              </label>
              <p className="text-xs text-ink-muted">
                Approved or edited drafts are kept unless this is on.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <Button
                onClick={generate}
                disabled={!canGenerate}
              >
                Generate drafts
              </Button>
              {!gates.drafts_allowed && !running && (
                <span className="text-sm text-ink-muted">
                  {blockedMessage(gates.drafts_blocked_code)}
                </span>
              )}
            </div>
          </div>

          {generation.error !== null && (
            <p
              role="alert"
              className="text-sm text-danger"
            >
              {describeActionError(
                generation.error,
                "Drafts could not be started. Try again.",
              )}
            </p>
          )}
          {running && <LoadingLine>Writing drafts for review…</LoadingLine>}
          {failed && (
            <Notice
              tone="danger"
              role="alert"
              title={
                isUnavailableCode(jobs.outreach_drafts.error_code)
                  ? "Unavailable"
                  : "The last draft job failed"
              }
            >
              <p>{jobErrorMessage(jobs.outreach_drafts.error_code)}</p>
            </Notice>
          )}
        </div>
      )}

      {drafts && (
        <div className="space-y-4">
          {drafts.stale && (
            <Notice
              tone="warning"
              title="Out of date"
            >
              <p>
                The source role changed after these drafts were written.
                Review them before use.
              </p>
            </Notice>
          )}
          <WarningList warnings={warnings} />
          {drafts.payload.drafts?.length ? (
            <ul className="space-y-4">
              {drafts.payload.drafts.map((draft) => (
                <OutreachDraftEditor
                  key={`${draft.draft_id}-${draft.current_version}`}
                  runId={runId}
                  draft={draft}
                  draftsArtifactId={drafts.artifact_id}
                  stale={drafts.stale || staleIds.has(draft.draft_id)}
                  locked={running}
                />
              ))}
            </ul>
          ) : (
            <EmptyLine>No drafts have been written yet.</EmptyLine>
          )}
        </div>
      )}
    </section>
  );
}
