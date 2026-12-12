"use client";

import { useState, type ChangeEvent, type FormEvent } from "react";
import { Check, LoaderCircle, X } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Textarea } from "@/components/inputs/input";
import type {
  CampaignWorkflowApprovalPublic,
  CampaignWorkflowRunDetail,
  WorkflowPendingGatePublic,
} from "@/lib/api/generated/types.gen";
import { useRecordWorkflowApproval } from "@/hooks/use-campaign-workflow";
import { ArtifactDetails } from "@/components/campaigns/workflow/artifact-details";
import {
  HashText,
  StatusBadge,
  Tag,
} from "@/components/campaigns/workflow/workflow-ui";
import {
  GATE_LABELS,
  apiErrorCode,
  approvalsForGate,
  artifactVersion,
  describeApprovalError,
  formatDateTime,
  nodeLabel,
  type ApprovalErrorView,
} from "@/components/campaigns/workflow/workflow-utils";

type Decision = "approved" | "rejected";

function PriorDecisions({
  approvals,
  currentHash,
}: {
  approvals: CampaignWorkflowApprovalPublic[];
  currentHash: string;
}) {
  if (approvals.length === 0) {
    return (
      <p className="text-sm text-ink-muted">
        No decisions have been recorded for this gate yet.
      </p>
    );
  }
  return (
    <ul className="divide-y divide-border-subtle">
      {approvals.map((approval) => (
        <li
          key={approval.id}
          className="space-y-1 py-2.5 first:pt-0 last:pb-0"
        >
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <StatusBadge status={approval.decision} />
            <span className="text-xs text-ink-muted">
              {formatDateTime(approval.created_at)}
            </span>
            <span className="inline-flex items-center gap-1 text-xs text-ink-muted">
              on
              <HashText
                value={approval.artifact_hash}
                label="decided hash"
              />
            </span>
            {approval.artifact_hash === currentHash ? (
              <Tag tone="brand">This version</Tag>
            ) : (
              <Tag>Older version</Tag>
            )}
          </div>
          {approval.rationale && (
            <p className="whitespace-pre-wrap text-sm text-ink-secondary">
              {approval.rationale}
            </p>
          )}
        </li>
      ))}
    </ul>
  );
}

/**
 * Review and decide one pending gate. The decision is bound to the artifact id
 * and output hash rendered here; the server rejects it if either is stale.
 */
export function ApprovalPanel({
  run,
  gate,
  lockedReason,
  onResult,
}: {
  run: CampaignWorkflowRunDetail;
  gate: WorkflowPendingGatePublic;
  /** Set when an earlier gate must be decided first; disables decisions. */
  lockedReason?: string;
  onResult: (result: { decision: Decision } | { error: ApprovalErrorView }) => void;
}) {
  const [rationale, setRationale] = useState("");
  const [rationaleError, setRationaleError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<Decision | null>(null);
  const approval = useRecordWorkflowApproval(run.id);
  const artifact = run.artifacts.find((item) => item.id === gate.artifact_id);
  const contentMatches =
    artifact !== undefined && artifact.output_hash === gate.artifact_hash;
  const gateLabel = GATE_LABELS[gate.gate];
  const fieldId = `workflow-rationale-${gate.gate}`;
  const busy = submitting !== null || approval.isRecording;
  const canDecide = contentMatches && !lockedReason;

  async function decide(decision: Decision) {
    if (!artifact || !canDecide || busy) return;
    const trimmed = rationale.trim();
    if (decision === "rejected" && !trimmed) {
      setRationaleError("Explain why you are rejecting this output.");
      return;
    }
    setRationaleError(null);
    setSubmitting(decision);
    try {
      await approval.record({
        artifact_id: artifact.id,
        artifact_hash: artifact.output_hash,
        gate: gate.gate,
        decision,
        rationale: trimmed || null,
      });
      // A rejected version stays pending under the same key, so clear the
      // text: a rejection rationale must never be reused for an approval.
      setRationale("");
      onResult({ decision });
    } catch (error) {
      const view = describeApprovalError(error);
      if (apiErrorCode(error) === "approval_rationale_required") {
        setRationaleError(view.message);
      } else {
        onResult({ error: view });
      }
    } finally {
      setSubmitting(null);
    }
  }

  function onRationaleChange(event: ChangeEvent<HTMLTextAreaElement>) {
    setRationale(event.target.value);
    if (rationaleError) setRationaleError(null);
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void decide("approved");
  }

  return (
    <section
      aria-label={gateLabel}
      className="material-glass-featured space-y-6 rounded-2xl border border-brand/30 p-5 sm:p-6"
    >
      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-lg font-semibold text-ink">{gateLabel}</h3>
          {gate.latest_decision === "rejected" ? (
            <Tag tone="danger">Rejected — awaiting a new decision</Tag>
          ) : (
            <Tag tone="brand">Awaiting your review</Tag>
          )}
        </div>
        <p className="text-sm text-ink-secondary">
          You are reviewing the {gate.node_id} {nodeLabel(gate.node_id)} output
          below. Your decision applies only to this exact version.
        </p>
        <dl className="grid gap-3 rounded-xl border border-border-subtle p-3 sm:grid-cols-2">
          <div className="min-w-0">
            <dt className="text-xs font-medium text-ink-muted">Artifact id</dt>
            <dd className="break-all font-mono text-xs text-ink">
              {gate.artifact_id}
            </dd>
          </div>
          <div className="min-w-0">
            <dt className="text-xs font-medium text-ink-muted">
              Output hash (bound to this decision)
            </dt>
            <dd className="break-all font-mono text-xs text-ink">
              {gate.artifact_hash}
            </dd>
          </div>
        </dl>
      </header>

      {artifact && contentMatches ? (
        <ArtifactDetails
          artifact={artifact}
          version={artifactVersion(artifact, run.artifacts)}
        />
      ) : (
        <p
          role="alert"
          className="text-sm text-danger"
        >
          The stored content for this gate does not match what was loaded.
          Refresh the run before deciding.
        </p>
      )}

      <section className="space-y-2">
        <h4 className="text-sm font-semibold text-ink">Decision history</h4>
        <PriorDecisions
          approvals={approvalsForGate(run.approvals, gate.gate)}
          currentHash={gate.artifact_hash}
        />
      </section>

      <form
        onSubmit={onSubmit}
        className="space-y-4 border-t border-border-subtle pt-5"
        noValidate
      >
        {lockedReason && (
          <p
            role="status"
            className="rounded-xl border border-border-subtle p-3 text-sm text-ink-secondary"
          >
            {lockedReason}
          </p>
        )}
        <Field
          label="Rationale (required to reject)"
          htmlFor={fieldId}
        >
          <Textarea
            id={fieldId}
            rows={3}
            maxLength={2000}
            value={rationale}
            onChange={onRationaleChange}
            aria-invalid={rationaleError ? true : undefined}
            aria-describedby={rationaleError ? `${fieldId}-error` : undefined}
            disabled={busy}
            placeholder="What did you check? What must change?"
          />
        </Field>
        {rationaleError && (
          <p
            id={`${fieldId}-error`}
            role="alert"
            className="text-sm text-danger"
          >
            {rationaleError}
          </p>
        )}
        <div className="flex flex-col gap-3 sm:flex-row">
          <Button
            type="submit"
            disabled={busy || !canDecide}
          >
            {submitting === "approved" ? (
              <LoaderCircle
                size={16}
                aria-hidden="true"
                className="animate-spin"
              />
            ) : (
              <Check
                size={16}
                aria-hidden="true"
              />
            )}
            {submitting === "approved" ? "Approving…" : "Approve this version"}
          </Button>
          <Button
            variant="secondary"
            disabled={busy || !canDecide}
            onClick={() => void decide("rejected")}
          >
            {submitting === "rejected" ? (
              <LoaderCircle
                size={16}
                aria-hidden="true"
                className="animate-spin"
              />
            ) : (
              <X
                size={16}
                aria-hidden="true"
              />
            )}
            {submitting === "rejected" ? "Rejecting…" : "Reject"}
          </Button>
        </div>
      </form>
    </section>
  );
}
