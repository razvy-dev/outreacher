"use client";

import { Recycle } from "lucide-react";
import type {
  CampaignWorkflowArtifactPublic,
  CampaignWorkflowAttemptPublic,
} from "@/lib/api/generated/types.gen";
import {
  EmptyLine,
  HashText,
  PanelHeading,
  StatusBadge,
  Tag,
} from "@/components/campaigns/workflow/workflow-ui";
import {
  buildStages,
  formatDateTime,
  formatElapsed,
  isRedactedKey,
  nodeLabel,
  stageOutcomeTags,
  type NodeStage,
  type OutcomeTag,
} from "@/components/campaigns/workflow/workflow-utils";

type StageAttempt = NodeStage["attempts"][number];

function ProviderLine({ attempt }: { attempt: StageAttempt }) {
  const parts = [
    attempt.provider && `provider ${attempt.provider}`,
    attempt.model_version && `model ${attempt.model_version}`,
    attempt.service_version && `service ${attempt.service_version}`,
    attempt.prompt_id && `prompt ${attempt.prompt_id}`,
  ].filter(Boolean);
  if (parts.length === 0) return null;
  return (
    <p className="break-words font-mono text-xs text-ink-muted">
      {parts.join(" · ")}
    </p>
  );
}

function UsageLine({ usage }: { usage: Record<string, unknown> }) {
  const entries = Object.entries(usage).filter(
    ([key, value]) =>
      !isRedactedKey(key) &&
      (typeof value === "number" || typeof value === "string"),
  );
  if (entries.length === 0) return null;
  return (
    <p className="font-mono text-xs text-ink-muted">
      {entries.map(([key, value]) => `${key} ${value}`).join(" · ")}
    </p>
  );
}

function SafeError({ attempt }: { attempt: StageAttempt }) {
  if (!attempt.error) return null;
  return (
    <p className="text-sm text-danger">
      <code className="font-mono text-xs font-semibold">
        {attempt.error.code}
      </code>
      <span className="ml-2 text-ink-secondary">{attempt.error.message}</span>
    </p>
  );
}

function AttemptRow({
  attempt,
  onViewArtifact,
}: {
  attempt: StageAttempt;
  onViewArtifact: (artifactId: string) => void;
}) {
  return (
    <li className="space-y-1.5 py-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-semibold text-ink">Attempt {attempt.attempt}</span>
        <StatusBadge status={attempt.status} />
        {attempt.reused && (
          <Tag tone="info">
            <Recycle
              size={12}
              aria-hidden="true"
            />
            Reused output
          </Tag>
        )}
        <span
          className="text-xs text-ink-muted"
          data-numeric
        >
          {formatDateTime(attempt.started_at)} ·{" "}
          {formatElapsed(attempt.elapsed_ms)}
        </span>
      </div>
      <ProviderLine attempt={attempt} />
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-muted">
        <span className="inline-flex items-center gap-1">
          input
          <HashText
            value={attempt.input_hash}
            label="input hash"
          />
        </span>
        {attempt.output_hash && (
          <span className="inline-flex items-center gap-1">
            output
            <HashText
              value={attempt.output_hash}
              label="output hash"
            />
          </span>
        )}
        {attempt.prompt_hash && (
          <span className="inline-flex items-center gap-1">
            prompt
            <HashText
              value={attempt.prompt_hash}
              label="prompt hash"
            />
          </span>
        )}
      </div>
      <UsageLine usage={attempt.usage} />
      <SafeError attempt={attempt} />
      {attempt.output_artifact_ids.map((artifactId) => (
        <button
          key={artifactId}
          type="button"
          onClick={() => onViewArtifact(artifactId)}
          className="cursor-pointer text-xs font-semibold text-brand hover:underline focus-visible:outline-2 focus-visible:outline-brand"
        >
          View output artifact
        </button>
      ))}
    </li>
  );
}

function StageRow({
  stage,
  outputStatus,
  outcomeTags,
  onViewArtifact,
}: {
  stage: NodeStage;
  /** Domain status carried by the output payload (e.g. N01 ready/blocked). */
  outputStatus: string | null;
  /** Minimal-change outcome chips (no change, passthrough, kept music...). */
  outcomeTags: OutcomeTag[];
  onViewArtifact: (artifactId: string) => void;
}) {
  const latest = stage.attempts.at(-1);
  if (!latest) return null;
  return (
    <li className="py-4 first:pt-0 last:pb-0">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 space-y-1">
          <p className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs font-semibold text-ink-muted">
              {stage.nodeId}
            </span>
            <span className="font-semibold text-ink">
              {nodeLabel(stage.nodeId)}
            </span>
            {latest.reused && (
              <Tag tone="info">
                <Recycle
                  size={12}
                  aria-hidden="true"
                />
                Reused
              </Tag>
            )}
          </p>
          <ProviderLine attempt={latest} />
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-3 text-xs text-ink-muted">
          <StatusBadge status={latest.status} />
          {outputStatus && <StatusBadge status={outputStatus} />}
          {outcomeTags.map((tag) => (
            <Tag
              key={tag.label}
              tone={tag.tone}
            >
              {tag.label}
            </Tag>
          ))}
          <span data-numeric>
            {stage.attempts.length} attempt
            {stage.attempts.length === 1 ? "" : "s"}
          </span>
          <span data-numeric>{formatElapsed(latest.elapsed_ms)}</span>
        </div>
      </div>
      <div className="mt-2">
        <SafeError attempt={latest} />
      </div>
      <details className="mt-2">
        <summary className="cursor-pointer text-xs font-medium text-ink-secondary hover:text-ink focus-visible:outline-2 focus-visible:outline-brand">
          Attempt history
        </summary>
        <ol className="mt-1 divide-y divide-border-subtle border-l border-border-subtle pl-4">
          {stage.attempts.map((attempt) => (
            <AttemptRow
              key={attempt.id}
              attempt={attempt}
              onViewArtifact={onViewArtifact}
            />
          ))}
        </ol>
      </details>
    </li>
  );
}

/** Node-by-node history of the attempts that actually ran (no placeholders). */
export function StageTimeline({
  attempts,
  artifacts,
  onViewArtifact,
}: {
  attempts: CampaignWorkflowAttemptPublic[];
  artifacts: CampaignWorkflowArtifactPublic[];
  onViewArtifact: (artifactId: string) => void;
}) {
  const stages = buildStages(attempts);
  const artifactsById = new Map(artifacts.map((item) => [item.id, item]));
  // A blocked N01 snapshot is a *succeeded* attempt; show the payload status.
  const outputStatus = (stage: NodeStage): string | null => {
    const outputId = stage.attempts.at(-1)?.output_artifact_ids[0];
    const status = outputId
      ? artifactsById.get(outputId)?.payload.status
      : undefined;
    return status === "blocked" || status === "ready" ? status : null;
  };
  const outcomeTags = (stage: NodeStage): OutcomeTag[] => {
    const outputId = stage.attempts.at(-1)?.output_artifact_ids[0];
    const payload = outputId ? artifactsById.get(outputId)?.payload : undefined;
    return stageOutcomeTags(stage.nodeId, payload);
  };
  return (
    <section
      aria-label="Stage history"
      className="material-glass space-y-5 rounded-2xl border border-border-subtle p-5 sm:p-6"
    >
      <PanelHeading
        title="Stage history"
        description="Nodes that have run, in pipeline order. Errors are safe summaries; reused means a retry returned an output that was already stored."
      />
      {stages.length === 0 ? (
        <EmptyLine>No node has run for this workflow yet.</EmptyLine>
      ) : (
        <ol className="divide-y divide-border-subtle">
          {stages.map((stage) => (
            <StageRow
              key={stage.nodeId}
              stage={stage}
              outputStatus={outputStatus(stage)}
              outcomeTags={outcomeTags(stage)}
              onViewArtifact={onViewArtifact}
            />
          ))}
        </ol>
      )}
    </section>
  );
}
