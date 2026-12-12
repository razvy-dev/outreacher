"use client";

import { Download, ExternalLink, Lock, RefreshCw } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { useCampaignWorkflowExport } from "@/hooks/use-campaign-workflow";
import {
  HashText,
  LoadingLine,
  Meta,
  PanelHeading,
  StatusBadge,
  Tag,
  WarningList,
} from "@/components/campaigns/workflow/workflow-ui";
import {
  apiErrorCode,
  formatDateTime,
  humanizeKey,
  nodeLabel,
} from "@/components/campaigns/workflow/workflow-utils";

/** N26 export: manifest hash, HTML report and video, after final approval. */
export function ExportPanel({ runId }: { runId: string }) {
  const exportQuery = useCampaignWorkflowExport(runId);
  const reportUrl = `/api/v1/campaign-workflow-runs/${runId}/export/report.html`;

  return (
    <section
      aria-label="Export"
      className="material-glass space-y-5 rounded-2xl border border-border-subtle p-5 sm:p-6"
    >
      <PanelHeading
        title="Export"
        description="Reproducible report and manifest built from the approved artifact versions."
      />
      {exportQuery.isPending ? (
        <LoadingLine>Checking export availability…</LoadingLine>
      ) : exportQuery.isError ? (
        apiErrorCode(exportQuery.error) === "final_approval_required" ? (
          <div
            role="status"
            className="flex items-start gap-3 rounded-xl border border-border-subtle p-4"
          >
            <Lock
              size={18}
              aria-hidden="true"
              className="mt-0.5 shrink-0 text-ink-muted"
            />
            <div className="space-y-1">
              <p className="font-semibold text-ink">Final approval required</p>
              <p className="text-sm text-ink-secondary">
                The export becomes available once the exact final render has
                been approved at the final output gate.
              </p>
            </div>
          </div>
        ) : (
          <div
            role="alert"
            className="space-y-3"
          >
            <p className="text-sm text-danger">
              The export could not be loaded. Try again in a moment.
            </p>
            <Button
              variant="secondary"
              onClick={() => void exportQuery.refetch()}
            >
              <RefreshCw
                size={16}
                aria-hidden="true"
              />
              Retry
            </Button>
          </div>
        )
      ) : (
        <ExportContent
          data={exportQuery.data}
          reportUrl={reportUrl}
        />
      )}
    </section>
  );
}

function ExportContent({
  data,
  reportUrl,
}: {
  data: NonNullable<ReturnType<typeof useCampaignWorkflowExport>["data"]>;
  reportUrl: string;
}) {
  const { manifest } = data;
  const sections = Object.entries(manifest.sections);
  return (
    <div className="space-y-5">
      <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Meta label="Manifest SHA-256">
          <HashText
            value={data.manifest_sha256}
            label="manifest sha256"
          />
        </Meta>
        <Meta label="Schema">
          <span className="font-mono text-xs">{manifest.schema_version}</span>
        </Meta>
        <Meta label="Generated at">{formatDateTime(manifest.generated_at)}</Meta>
        <Meta label="Final output">
          <span className="font-mono text-xs">{manifest.final_output.node_id}</span>{" "}
          <HashText
            value={manifest.final_output.output_hash}
            label="final output hash"
          />
        </Meta>
      </dl>

      <div className="flex flex-col gap-3 sm:flex-row">
        {data.report_html_available && (
          <a
            href={reportUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="ui-button ui-button-primary"
          >
            <ExternalLink
              size={16}
              aria-hidden="true"
            />
            Open report
          </a>
        )}
        {data.video_download_url ? (
          <a
            href={data.video_download_url}
            target="_blank"
            rel="noopener noreferrer"
            className="ui-button ui-button-secondary"
          >
            <Download
              size={16}
              aria-hidden="true"
            />
            Download video
          </a>
        ) : (
          <p className="self-center text-sm text-ink-muted">
            No verified video asset is attached to the final output.
          </p>
        )}
      </div>

      {manifest.warnings.length > 0 && (
        <section className="space-y-2">
          <h4 className="text-sm font-semibold text-ink">Warnings</h4>
          <WarningList warnings={manifest.warnings} />
        </section>
      )}
      {manifest.unknowns.length > 0 && (
        <section className="space-y-2">
          <h4 className="text-sm font-semibold text-ink">Unknowns</h4>
          <ul className="list-disc space-y-1 pl-5 text-sm text-ink-secondary">
            {manifest.unknowns.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>
      )}

      <section className="space-y-2">
        <h4 className="text-sm font-semibold text-ink">Report sections</h4>
        <ul className="divide-y divide-border-subtle">
          {sections.map(([name, section]) => (
            <li
              key={name}
              className="flex flex-col gap-1 py-2.5 sm:flex-row sm:items-center sm:justify-between"
            >
              <span className="text-sm text-ink">
                {humanizeKey(name)}
                {section.node_id && (
                  <span className="ml-2 font-mono text-xs text-ink-muted">
                    {section.node_id} · {nodeLabel(section.node_id)}
                  </span>
                )}
              </span>
              <span className="flex items-center gap-2">
                {section.status === "available" ? (
                  <>
                    <StatusBadge status="available" />
                    <HashText
                      value={section.output_hash}
                      label={`${name} hash`}
                    />
                  </>
                ) : (
                  <Tag>Unavailable</Tag>
                )}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
