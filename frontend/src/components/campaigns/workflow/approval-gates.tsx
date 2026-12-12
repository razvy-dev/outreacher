"use client";

import { useState } from "react";
import { AlertCircle, CheckCircle2, RefreshCw } from "lucide-react";
import { Button } from "@/components/buttons/button";
import type { CampaignWorkflowRunDetail } from "@/lib/api/generated/types.gen";
import { useRefreshCampaignWorkflow } from "@/hooks/use-campaign-workflow";
import { ApprovalPanel } from "@/components/campaigns/workflow/approval-panel";
import {
  EmptyLine,
  HashText,
  StatusBadge,
} from "@/components/campaigns/workflow/workflow-ui";
import {
  GATE_LABELS,
  approvalsForGate,
  formatDateTime,
  type ApprovalErrorView,
  type WorkflowGate,
} from "@/components/campaigns/workflow/workflow-utils";

type GateMessage =
  | { kind: "success"; text: string }
  | { kind: "error"; view: ApprovalErrorView };

type ApprovalResult =
  | { decision: "approved" | "rejected" }
  | { error: ApprovalErrorView };

const GATES: WorkflowGate[] = ["strategy", "final_output"];

function GateMessageView({
  message,
  onReload,
}: {
  message: GateMessage;
  onReload: () => void;
}) {
  if (message.kind === "success") {
    return (
      <p
        role="status"
        className="flex items-center gap-2 rounded-xl border border-success/40 bg-success/5 p-3 text-sm text-success"
      >
        <CheckCircle2
          size={16}
          aria-hidden="true"
        />
        {message.text}
      </p>
    );
  }
  return (
    <div
      role="alert"
      className="space-y-2 rounded-xl border border-danger/40 bg-danger/5 p-4"
    >
      <p className="flex items-center gap-2 font-semibold text-danger">
        <AlertCircle
          size={16}
          aria-hidden="true"
        />
        {message.view.title}
      </p>
      <p className="text-sm text-ink-secondary">{message.view.message}</p>
      {message.view.stale && (
        <Button
          variant="ghost"
          onClick={onReload}
        >
          <RefreshCw
            size={14}
            aria-hidden="true"
          />
          Reload run
        </Button>
      )}
    </div>
  );
}

/** Pending human gates for a run, plus the outcome of gates already decided. */
export function ApprovalGates({ run }: { run: CampaignWorkflowRunDetail }) {
  const [messages, setMessages] = useState<
    Partial<Record<WorkflowGate, GateMessage>>
  >({});
  const refresh = useRefreshCampaignWorkflow();

  function recordResult(gate: WorkflowGate, result: ApprovalResult) {
    const message: GateMessage =
      "error" in result
        ? { kind: "error", view: result.error }
        : {
            kind: "success",
            text: `${GATE_LABELS[gate]}: version ${result.decision}.`,
          };
    setMessages((current) => ({ ...current, [gate]: message }));
  }
  const pendingByGate = new Map(
    run.pending_gates.map((gate) => [gate.gate as WorkflowGate, gate]),
  );

  return (
    <div className="space-y-4">
      {GATES.map((gate) => {
        const pending = pendingByGate.get(gate);
        const message = messages[gate];
        const latestApproved = approvalsForGate(run.approvals, gate).find(
          (item) => item.decision === "approved",
        );
        const messageView = message && (
          <GateMessageView
            message={message}
            onReload={() => void refresh()}
          />
        );

        if (pending) {
          return (
            <div
              key={gate}
              className="space-y-3"
            >
              {messageView}
              <ApprovalPanel
                key={`${pending.artifact_id}-${pending.artifact_hash}`}
                run={run}
                gate={pending}
                lockedReason={
                  gate === "final_output" && pendingByGate.has("strategy")
                    ? "Decide the strategy approval first. The final output can only be approved after the current strategy version is approved."
                    : undefined
                }
                onResult={(result) => recordResult(gate, result)}
              />
            </div>
          );
        }

        if (latestApproved) {
          return (
            <div
              key={gate}
              className="space-y-3"
            >
              {messageView}
              <div className="material-glass flex flex-col gap-2 rounded-2xl border border-border-subtle p-4 sm:flex-row sm:items-center sm:justify-between">
                <p className="font-semibold text-ink">{GATE_LABELS[gate]}</p>
                <div className="flex flex-wrap items-center gap-3 text-xs text-ink-muted">
                  <StatusBadge status="approved" />
                  <span className="inline-flex items-center gap-1">
                    hash
                    <HashText
                      value={latestApproved.artifact_hash}
                      label="approved hash"
                    />
                  </span>
                  <span>{formatDateTime(latestApproved.created_at)}</span>
                </div>
              </div>
            </div>
          );
        }

        return message ? <div key={gate}>{messageView}</div> : null;
      })}
      {run.pending_gates.length === 0 &&
        !GATES.some((gate) =>
          approvalsForGate(run.approvals, gate).some(
            (item) => item.decision === "approved",
          ),
        ) && (
          <EmptyLine>
            No approval gate is waiting. Gates appear here once the strategy or
            final render has been produced.
          </EmptyLine>
        )}
    </div>
  );
}
