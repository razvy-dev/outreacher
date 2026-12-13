"use client";

import type { CampaignWorkflowArtifactPublic } from "@/lib/api/generated/types.gen";
import { AssetRefs } from "@/components/campaigns/workflow/asset-refs";
import { PayloadView } from "@/components/campaigns/workflow/payload-view";
import { VideoEditOutcome } from "@/components/campaigns/workflow/video-edit-outcome";
import { SnapshotSummary } from "@/components/campaigns/workflow/snapshot-summary";
import {
  HashText,
  Meta,
  WarningList,
} from "@/components/campaigns/workflow/workflow-ui";
import {
  formatDateTime,
  nodeLabel,
} from "@/components/campaigns/workflow/workflow-utils";

type Reference = Record<string, unknown>;

function referenceText(value: unknown): string {
  return typeof value === "string" || typeof value === "number"
    ? String(value)
    : "—";
}

function ReferenceList({
  title,
  references,
  primaryKey,
  secondaryKey,
}: {
  title: string;
  references: Reference[];
  primaryKey: string;
  secondaryKey: string;
}) {
  if (references.length === 0) return null;
  return (
    <section className="space-y-2">
      <h4 className="text-sm font-semibold text-ink">
        {title}
        <span className="ml-2 text-xs font-normal text-ink-muted">
          {references.length}
        </span>
      </h4>
      <ul className="divide-y divide-border-subtle text-sm">
        {references.map((reference, index) => (
          <li
            key={`${referenceText(reference[primaryKey])}-${index}`}
            className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2"
          >
            <span className="rounded-md border border-border-subtle px-1.5 py-0.5 text-xs text-ink-secondary">
              {referenceText(reference[secondaryKey])}
            </span>
            <code className="break-all font-mono text-xs text-ink">
              {referenceText(reference[primaryKey])}
            </code>
            {typeof reference.content_hash === "string" && (
              <HashText
                value={reference.content_hash}
                label="content hash"
              />
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Full read-only view of one stored artifact version. */
export function ArtifactDetails({
  artifact,
  version,
}: {
  artifact: CampaignWorkflowArtifactPublic;
  version?: { version: number; total: number };
}) {
  return (
    <div className="space-y-5">
      <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Meta label="Node">
          <span className="font-mono text-xs">{artifact.node_id}</span>{" "}
          {nodeLabel(artifact.node_id)}
        </Meta>
        <Meta label="Schema version">
          <span className="font-mono text-xs">{artifact.schema_version}</span>
        </Meta>
        <Meta label="Output hash">
          <HashText
            value={artifact.output_hash}
            label="output hash"
          />
        </Meta>
        <Meta label="Created">
          {formatDateTime(artifact.created_at)}
          {version && version.total > 1 && (
            <span className="ml-1 text-xs text-ink-muted">
              · v{version.version} of {version.total}
            </span>
          )}
        </Meta>
        <Meta label="Artifact id">
          <HashText
            value={artifact.id}
            label="artifact id"
          />
        </Meta>
        <Meta label="Input hash">
          <HashText
            value={artifact.input_hash}
            label="input hash"
          />
        </Meta>
      </dl>

      {artifact.warnings.length > 0 && (
        <section className="space-y-2">
          <h4 className="text-sm font-semibold text-ink">Warnings</h4>
          <WarningList warnings={artifact.warnings} />
        </section>
      )}

      {artifact.node_id === "N01" && (
        <SnapshotSummary payload={artifact.payload} />
      )}

      <VideoEditOutcome
        nodeId={artifact.node_id}
        payload={artifact.payload}
      />

      <ReferenceList
        title="Evidence"
        references={artifact.evidence_refs}
        primaryKey="reference_id"
        secondaryKey="kind"
      />
      <ReferenceList
        title="Claims"
        references={artifact.claims_refs}
        primaryKey="claim_id"
        secondaryKey="status"
      />

      {artifact.asset_refs.length > 0 && (
        <section className="space-y-2">
          <h4 className="text-sm font-semibold text-ink">Assets</h4>
          <AssetRefs assets={artifact.asset_refs} />
        </section>
      )}

      <section className="space-y-3">
        <h4 className="text-sm font-semibold text-ink">Output</h4>
        <PayloadView payload={artifact.payload} />
      </section>
    </div>
  );
}
