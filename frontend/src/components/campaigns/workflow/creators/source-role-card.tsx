"use client";

import { useState } from "react";
import { Button } from "@/components/buttons/button";
import {
  categoryLabel,
  describeActionError,
  isUnavailableCode,
  jobErrorMessage,
} from "@/components/campaigns/workflow/creators/creator-analogs-utils";
import {
  EvidenceDisclosure,
  EvidenceList,
  viewsFromRoleEvidence,
} from "@/components/campaigns/workflow/creators/evidence-list";
import {
  Notice,
  StepHeading,
} from "@/components/campaigns/workflow/creators/notice";
import {
  ProvenanceChip,
  provenanceOf,
  ROLE_FIELDS,
} from "@/components/campaigns/workflow/creators/source-role-fields";
import { SourceRoleForm } from "@/components/campaigns/workflow/creators/source-role-form";
import {
  EmptyLine,
  LoadingLine,
  Meta,
  Tag,
} from "@/components/campaigns/workflow/workflow-ui";
import { formatDateTime } from "@/components/campaigns/workflow/workflow-utils";
import { useProposeSourceRole } from "@/hooks/use-creator-analogs";
import type {
  CreatorAnalogsOverview,
  SourceCreatorRolePayload,
} from "@/lib/api/generated/types.gen";

function WhatWasRead({ payload }: { payload: SourceCreatorRolePayload }) {
  const materials = payload.materials_read ?? [];
  const limitations = payload.access_limitations ?? [];
  if (materials.length === 0 && limitations.length === 0) return null;

  return (
    <details className="min-w-0">
      <summary className="cursor-pointer text-sm font-medium text-ink-secondary hover:text-ink focus-visible:outline-2 focus-visible:outline-brand">
        What was read
      </summary>
      <div className="mt-2 space-y-3 text-sm">
        {materials.length === 0 ? (
          <EmptyLine>No campaign materials were available.</EmptyLine>
        ) : (
          <ul className="space-y-1">
            {materials.map((item) => (
              <li
                key={item.material_id}
                className="flex flex-wrap items-baseline gap-x-3 text-ink-secondary"
              >
                <span className="min-w-0 break-words">{item.label}</span>
                <span
                  className="font-mono text-xs text-ink-muted"
                  data-numeric
                >
                  {item.chars} characters
                </span>
                {item.truncated && <Tag>Truncated</Tag>}
                {!item.available && <Tag>Not available</Tag>}
              </li>
            ))}
          </ul>
        )}
        {limitations.length > 0 && (
          <ul className="list-disc space-y-0.5 pl-5 text-ink-muted">
            {limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        )}
      </div>
    </details>
  );
}

function RoleEvidence({ payload }: { payload: SourceCreatorRolePayload }) {
  const items = viewsFromRoleEvidence(payload.evidence ?? []);
  return (
    <EvidenceDisclosure
      count={items.length}
      label="Evidence for this role"
    >
      <EvidenceList items={items} />
    </EvidenceDisclosure>
  );
}

function ConfirmedSummary({
  payload,
  categoryLabels,
}: {
  payload: SourceCreatorRolePayload;
  categoryLabels: Record<string, string>;
}) {
  return (
    <dl className="grid gap-4 sm:grid-cols-2">
      {ROLE_FIELDS.map((item) => {
        const raw = payload[item.key];
        const value =
          item.key === "category" && payload.category
            ? categoryLabel(categoryLabels, payload.category)
            : raw;
        return (
          <Meta
            key={item.key}
            label={item.label}
          >
            <span className="flex flex-wrap items-center gap-2">
              <span className="min-w-0 break-words">
                {value || <span className="text-ink-muted">Unknown</span>}
              </span>
              <ProvenanceChip provenance={provenanceOf(payload, item.key)} />
            </span>
          </Meta>
        );
      })}
    </dl>
  );
}

/** Step 1: identify the source creator and confirm their role. */
export function SourceRoleCard({
  runId,
  overview,
}: {
  runId: string;
  overview: CreatorAnalogsOverview;
}) {
  const proposal = useProposeSourceRole(runId);
  const artifact = overview.source_role ?? null;
  /*
   * The form is open for one specific artifact (or "manual" when none exists).
   * Saving creates a new artifact, which closes the form without extra state.
   */
  const formKey = artifact?.artifact_id ?? "manual";
  const [openFor, setOpenFor] = useState<string | null>(null);
  const formOpen = openFor === formKey;
  const setFormOpen = (open: boolean) => setOpenFor(open ? formKey : null);
  const payload = artifact?.payload ?? null;
  const job = overview.jobs.source_role;
  const anyJobRunning =
    job.status === "running" ||
    overview.jobs.discovery.status === "running" ||
    overview.jobs.outreach_drafts.status === "running";
  const running = job.status === "running" || proposal.isPending;
  const failed = job.status === "failed" && !running;
  const headingId = `creators-${runId}-step-1`;
  const status = payload?.status;

  const proposeError =
    proposal.error !== null
      ? describeActionError(
          proposal.error,
          "The proposal could not be started. Try again.",
        )
      : null;

  const heading = (
    <StepHeading
      id={headingId}
      step={1}
      title="Source creator and role"
    />
  );

  function proposeAgain() {
    setFormOpen(false);
    proposal.propose();
  }

  const failure =
    failed && status !== "confirmed" && status !== "no_creator" ? (
      <Notice
        tone="danger"
        role="alert"
        title={
          isUnavailableCode(job.error_code)
            ? "Unavailable"
            : "The last attempt failed"
        }
      >
        <p>{jobErrorMessage(job.error_code)}</p>
      </Notice>
    ) : null;

  const errors = proposeError ? (
    <p
      role="alert"
      className="text-sm text-danger"
    >
      {proposeError}
    </p>
  ) : null;

  /* No artifact yet, or the user chose to enter the role by hand. */
  if (artifact === null || payload === null) {
    return (
      <section
        aria-labelledby={headingId}
        className="space-y-4"
      >
        {heading}
        {formOpen ? (
          <SourceRoleForm
            runId={runId}
            artifactId={null}
            payload={null}
            disabled={anyJobRunning}
            leadText="Enter the creator and role to continue. It is stored as stated by you, not verified."
            onDone={() => setFormOpen(false)}
            onCancel={() => setFormOpen(false)}
          />
        ) : (
          <>
            <p className="text-sm text-ink-secondary">
              Find the creator used or mentioned in the source campaign and
              propose their role from the campaign materials and public
              evidence. Nothing is searched until you confirm the role.
            </p>
            {running && <LoadingLine>Reading campaign materials…</LoadingLine>}
            {failure}
            {errors}
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <Button
                onClick={() => proposal.propose()}
                disabled={anyJobRunning || proposal.isPending}
              >
                Propose from campaign materials
              </Button>
              <Button
                variant="ghost"
                onClick={() => setFormOpen(true)}
                disabled={running}
              >
                Enter manually
              </Button>
            </div>
          </>
        )}
      </section>
    );
  }

  if (status === "confirmed" && !formOpen) {
    return (
      <section
        aria-labelledby={headingId}
        className="space-y-4"
      >
        {heading}
        <div className="flex flex-wrap items-center gap-2">
          <Tag tone="success">Confirmed</Tag>
          <span
            className="font-mono text-xs text-ink-muted"
            data-numeric
          >
            {formatDateTime(payload.confirmed_at)}
          </span>
        </div>
        <ConfirmedSummary
          payload={payload}
          categoryLabels={overview.category_labels}
        />
        {payload.confirmation_note && (
          <p className="break-words text-sm text-ink-secondary">
            Your note: {payload.confirmation_note}
          </p>
        )}
        <RoleEvidence payload={payload} />
        <WhatWasRead payload={payload} />
        <div>
          <Button
            variant="ghost"
            onClick={() => setFormOpen(true)}
            disabled={anyJobRunning}
          >
            Correct role
          </Button>
          <p className="mt-1 text-xs text-ink-muted">
            Saving a correction creates a new confirmation and marks results
            found with the old role as out of date.
          </p>
        </div>
      </section>
    );
  }

  if (status === "no_creator" && !formOpen) {
    return (
      <section
        aria-labelledby={headingId}
        className="space-y-3"
      >
        {heading}
        <Notice
          tone="info"
          title="Marked as: no creator in this campaign. Analog search is skipped."
        />
        <Button
          variant="ghost"
          onClick={() => setFormOpen(true)}
          disabled={anyJobRunning}
        >
          Change
        </Button>
      </section>
    );
  }

  /* proposed, unknown, or a confirmed/no_creator role being corrected. */
  const isUnknown = status === "unknown";
  const isProposal = status === "proposed" || isUnknown;
  const formPayload = isUnknown ? null : payload;

  return (
    <section
      aria-labelledby={headingId}
      className="space-y-4"
    >
      {heading}
      <div className="flex flex-wrap items-center gap-2">
        {status === "proposed" && <Tag tone="info">Proposed, not confirmed</Tag>}
        {isUnknown && <Tag>Unknown</Tag>}
        {!isProposal && <Tag tone="info">Correcting the confirmed role</Tag>}
      </div>
      {isUnknown && (
        <p className="break-words text-sm text-ink-secondary">
          {payload.unknown_reason ??
            "The creator could not be identified from the evidence."}
        </p>
      )}
      {running && <LoadingLine>Reading campaign materials…</LoadingLine>}
      {failure}
      {errors}
      <SourceRoleForm
        key={artifact.artifact_id}
        runId={runId}
        artifactId={artifact.artifact_id}
        payload={formPayload}
        disabled={running || anyJobRunning}
        leadText={
          isUnknown
            ? "Enter the creator and role to continue."
            : isProposal
              ? "This is a proposal based on the evidence shown. Confirm or correct it before searching."
              : "Correct the role. Saving creates a new confirmation."
        }
        onDone={() => setFormOpen(false)}
        onCancel={isProposal ? undefined : () => setFormOpen(false)}
        onProposeAgain={isProposal ? proposeAgain : undefined}
      />
      <RoleEvidence payload={payload} />
      <WhatWasRead payload={payload} />
    </section>
  );
}
