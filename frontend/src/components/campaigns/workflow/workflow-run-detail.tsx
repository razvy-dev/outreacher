"use client";

import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/buttons/button";
import {
  useCampaignWorkflowRun,
  useRefreshCampaignWorkflow,
} from "@/hooks/use-campaign-workflow";
import { ArtifactViewer } from "@/components/campaigns/workflow/artifact-viewer";
import { CreatorAnalogsPanel } from "@/components/campaigns/workflow/creators/creator-analogs-panel";
import { ExportPanel } from "@/components/campaigns/workflow/export-panel";
import { StageTimeline } from "@/components/campaigns/workflow/stage-timeline";
import {
  HashText,
  LoadingLine,
  Meta,
  StatusBadge,
} from "@/components/campaigns/workflow/workflow-ui";
import {
  apiErrorStatus,
  formatDateTime,
} from "@/components/campaigns/workflow/workflow-utils";

/** Review one automated run's stages, artifacts and export. */
export function WorkflowRunDetail({
  runId,
  countryName,
}: {
  runId: string;
  countryName: string;
}) {
  const run = useCampaignWorkflowRun(runId);
  const refresh = useRefreshCampaignWorkflow();
  const [selectedArtifactId, setSelectedArtifactId] = useState<string | null>(
    null,
  );

  function viewArtifact(artifactId: string) {
    setSelectedArtifactId(artifactId);
    document
      .getElementById("workflow-artifacts")
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  if (run.isPending) {
    return <LoadingLine>Loading run details…</LoadingLine>;
  }

  if (run.isError) {
    return (
      <div
        role="alert"
        className="space-y-3"
      >
        <p className="text-sm text-danger">
          {apiErrorStatus(run.error) === 404
            ? "This run is no longer available to your organization."
            : "Run details could not be loaded."}
        </p>
        <Button
          variant="secondary"
          onClick={() => void run.refetch()}
        >
          <RefreshCw
            size={16}
            aria-hidden="true"
          />
          Retry
        </Button>
      </div>
    );
  }

  const detail = run.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <dl className="grid flex-1 grid-cols-2 gap-4 lg:grid-cols-5">
          <Meta label="Market">
            {countryName}{" "}
            <span className="font-mono text-xs text-ink-muted">
              {detail.country_code}
            </span>
          </Meta>
          <Meta label="Run status">
            <StatusBadge status={detail.status} />
          </Meta>
          <Meta label="Started">{formatDateTime(detail.started_at)}</Meta>
          <Meta label="Finished">{formatDateTime(detail.finished_at)}</Meta>
          <Meta label="Run id">
            <HashText
              value={detail.id}
              label="run id"
            />
          </Meta>
        </dl>
        <Button
          variant="secondary"
          onClick={() => void refresh()}
          disabled={run.isFetching}
        >
          <RefreshCw
            size={16}
            aria-hidden="true"
            className={run.isFetching ? "animate-spin" : undefined}
          />
          {run.isFetching ? "Refreshing…" : "Refresh"}
        </Button>
      </div>

      <StageTimeline
        attempts={detail.attempts}
        artifacts={detail.artifacts}
        onViewArtifact={viewArtifact}
      />

      <div
        id="workflow-artifacts"
        className="scroll-mt-6"
      >
        <ArtifactViewer
          artifacts={detail.artifacts}
          selectedId={selectedArtifactId}
          onSelect={setSelectedArtifactId}
        />
      </div>

      <ExportPanel runId={detail.id} />

      <CreatorAnalogsPanel
        runId={detail.id}
        countryName={countryName}
      />
    </div>
  );
}
