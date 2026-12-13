"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/buttons/button";
import {
  useCampaignWorkflowRun,
  useRefreshCampaignWorkflow,
} from "@/hooks/use-campaign-workflow";
import { ApprovalGates } from "@/components/campaigns/workflow/approval-gates";
import { ArtifactViewer } from "@/components/campaigns/workflow/artifact-viewer";
import { CreatorsAnalogsPanel } from "@/components/campaigns/workflow/creators/creators-analogs-panel";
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

/** Everything about one run: gates first, then history, artifacts, export. */
export function WorkflowRunDetail({
  runId,
  countryName,
}: {
  runId: string;
  countryName: string;
}) {
  const run = useCampaignWorkflowRun(runId);
  const refresh = useRefreshCampaignWorkflow();
  const searchParams = useSearchParams();
  const [selectedArtifactId, setSelectedArtifactId] = useState<string | null>(
    null,
  );
  const [tabOverride, setTabOverride] = useState<"pipeline" | "creators" | null>(
    null,
  );
  const activeTab: "pipeline" | "creators" =
    tabOverride ??
    (searchParams.get("tab") === "creators" ? "creators" : "pipeline");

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

      <div
        role="tablist"
        aria-label="Run sections"
        className="flex gap-2 border-b border-border-subtle pb-2"
      >
        <Button
          type="button"
          role="tab"
          aria-selected={activeTab === "pipeline"}
          variant={activeTab === "pipeline" ? "primary" : "secondary"}
          onClick={() => setTabOverride("pipeline")}
        >
          Pipeline & Artifacts
        </Button>
        <Button
          type="button"
          role="tab"
          aria-selected={activeTab === "creators"}
          variant={activeTab === "creators" ? "primary" : "secondary"}
          onClick={() => setTabOverride("creators")}
        >
          Creators & Outreach
        </Button>
      </div>

      {activeTab === "creators" ? (
        <CreatorsAnalogsPanel runId={detail.id} />
      ) : (
        <>
          <ApprovalGates run={detail} />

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
        </>
      )}
    </div>
  );
}
