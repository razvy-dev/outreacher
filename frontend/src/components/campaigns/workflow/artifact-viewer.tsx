"use client";

import type { CampaignWorkflowArtifactPublic } from "@/lib/api/generated/types.gen";
import { Field } from "@/components/inputs/field";
import { Select } from "@/components/inputs/input";
import { ArtifactDetails } from "@/components/campaigns/workflow/artifact-details";
import {
  EmptyLine,
  PanelHeading,
} from "@/components/campaigns/workflow/workflow-ui";
import {
  artifactVersion,
  nodeLabel,
  shortHash,
  sortArtifacts,
} from "@/components/campaigns/workflow/workflow-utils";

/** Pick any stored artifact version of the run and inspect it read-only. */
export function ArtifactViewer({
  artifacts,
  selectedId,
  onSelect,
}: {
  artifacts: CampaignWorkflowArtifactPublic[];
  selectedId: string | null;
  onSelect: (artifactId: string) => void;
}) {
  const ordered = sortArtifacts(artifacts);
  const selected =
    ordered.find((item) => item.id === selectedId) ?? ordered[0];

  return (
    <section
      aria-label="Artifacts"
      className="material-glass space-y-5 rounded-2xl border border-border-subtle p-5 sm:p-6"
    >
      <PanelHeading
        title="Artifacts"
        description="Stored, immutable node outputs. Each version is identified by its output hash."
      />
      {ordered.length === 0 || !selected ? (
        <EmptyLine>No artifacts have been stored for this run yet.</EmptyLine>
      ) : (
        <>
          <Field
            label="Artifact version"
            htmlFor="workflow-artifact-select"
          >
            <Select
              id="workflow-artifact-select"
              value={selected.id}
              onChange={(event) => onSelect(event.target.value)}
            >
              {ordered.map((artifact) => {
                const version = artifactVersion(artifact, artifacts);
                return (
                  <option
                    key={artifact.id}
                    value={artifact.id}
                  >
                    {`${artifact.node_id} · ${nodeLabel(artifact.node_id)} · v${version.version}/${version.total} · ${shortHash(artifact.output_hash)}`}
                  </option>
                );
              })}
            </Select>
          </Field>
          <ArtifactDetails
            artifact={selected}
            version={artifactVersion(selected, artifacts)}
          />
        </>
      )}
    </section>
  );
}
