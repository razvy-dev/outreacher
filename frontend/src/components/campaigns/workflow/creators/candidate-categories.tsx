"use client";

import { useMemo } from "react";
import { Search } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { CandidateCard } from "@/components/campaigns/workflow/creators/candidate-card";
import {
  blockedMessage,
  categoryLabel,
  describeActionError,
  EXCLUSION_LABELS,
  evidenceById,
  groupByCategory,
  isUnavailableCode,
  jobErrorMessage,
} from "@/components/campaigns/workflow/creators/creator-analogs-utils";
import {
  Notice,
  StepHeading,
} from "@/components/campaigns/workflow/creators/notice";
import {
  EmptyLine,
  LoadingLine,
  Tag,
} from "@/components/campaigns/workflow/workflow-ui";
import { formatDateTime } from "@/components/campaigns/workflow/workflow-utils";
import { useStartCreatorDiscovery } from "@/hooks/use-creator-analogs";
import type {
  CandidatesArtifact,
  CreatorAnalogsOverview,
} from "@/lib/api/generated/types.gen";

type CandidateCategoriesProps = {
  runId: string;
  overview: CreatorAnalogsOverview;
  selectedIds: ReadonlySet<string>;
  onSelectedChange: (candidateId: string, selected: boolean) => void;
};

function ResultBanners({ artifact }: { artifact: CandidatesArtifact }) {
  const payload = artifact.payload;
  const limitations = payload.access_limitations ?? [];

  return (
    <div className="space-y-3">
      {artifact.stale && (
        <Notice
          tone="warning"
          title="Out of date"
        >
          <p>
            The source role changed after this search. These results are out
            of date.
          </p>
        </Notice>
      )}
      {payload.status === "insufficient_evidence" && (
        <Notice
          tone="warning"
          title="Insufficient evidence: no contactable creator was found."
        >
          <p>No candidates were invented to fill the gap.</p>
          {payload.status_message && <p>{payload.status_message}</p>}
        </Notice>
      )}
      {payload.status === "unavailable" && (
        <Notice
          tone="danger"
          title="Unavailable: candidate pages could not be read with public access."
        >
          {payload.status_message && <p>{payload.status_message}</p>}
          {limitations.length > 0 && (
            <ul className="list-disc space-y-0.5 pl-5">
              {limitations.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          )}
        </Notice>
      )}
    </div>
  );
}

function LeftOutDetails({ artifact }: { artifact: CandidatesArtifact }) {
  const payload = artifact.payload;
  const excluded = payload.excluded ?? [];
  const limitations = payload.access_limitations ?? [];
  const search = payload.search;

  return (
    <details className="min-w-0">
      <summary className="cursor-pointer text-sm font-medium text-ink-secondary hover:text-ink focus-visible:outline-2 focus-visible:outline-brand">
        Why some were left out
      </summary>
      <div className="mt-3 space-y-4 text-sm">
        {excluded.length === 0 ? (
          <EmptyLine>No exclusions were recorded.</EmptyLine>
        ) : (
          <div className="space-y-1">
            <p className="text-ink-muted">
              Counts only. Excluded people are not named.
            </p>
            <ul className="space-y-1">
              {excluded.map((item) => (
                <li
                  key={item.reason}
                  className="flex items-baseline justify-between gap-4"
                >
                  <span className="text-ink-secondary">
                    {EXCLUSION_LABELS[item.reason]}
                  </span>
                  <span
                    className="font-mono text-ink"
                    data-numeric
                  >
                    {item.count}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
        <dl className="grid gap-x-4 gap-y-1 text-xs sm:grid-cols-[10rem_1fr]">
          <dt className="text-ink-muted">Search provider</dt>
          <dd className="font-mono text-ink-secondary">
            {search.provider ?? "openai_web_search"}
          </dd>
          <dt className="text-ink-muted">Searches succeeded / failed</dt>
          <dd
            className="font-mono text-ink-secondary"
            data-numeric
          >
            {search.calls_succeeded} / {search.calls_failed}
          </dd>
          <dt className="text-ink-muted">Pages read / failed</dt>
          <dd
            className="font-mono text-ink-secondary"
            data-numeric
          >
            {search.pages_fetched} / {search.pages_failed}
          </dd>
          <dt className="text-ink-muted">Generated</dt>
          <dd
            className="font-mono text-ink-secondary"
            data-numeric
          >
            {formatDateTime(payload.generated_at)}
          </dd>
        </dl>
        {limitations.length > 0 && (
          <div className="space-y-1">
            <p className="font-medium text-ink-secondary">Access limitations</p>
            <ul className="list-disc space-y-0.5 pl-5 text-ink-muted">
              {limitations.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </details>
  );
}

function CategorySections({
  runId,
  overview,
  artifact,
  jobRunning,
  selectedIds,
  onSelectedChange,
}: {
  runId: string;
  overview: CreatorAnalogsOverview;
  artifact: CandidatesArtifact | null;
  jobRunning: boolean;
  selectedIds: ReadonlySet<string>;
  onSelectedChange: (candidateId: string, selected: boolean) => void;
}) {
  const payload = artifact?.payload;
  const evidence = useMemo(
    () => evidenceById(payload?.evidence),
    [payload?.evidence],
  );
  const groups = groupByCategory(payload?.candidates ?? []);
  const partial = payload !== undefined && payload.status !== "ok";
  const emptyText = payload
    ? "No contactable candidate with public evidence was found in this category."
    : jobRunning
      ? "Waiting for the search to finish."
      : "Not searched yet.";
  const hasAny = groups.some((group) => group.candidates.length > 0);

  return (
    <div className="space-y-5">
      {partial && hasAny && (
        <p className="text-sm font-medium text-ink-secondary">
          Verified so far
        </p>
      )}
      {groups.map((group) => {
        const label = categoryLabel(overview.category_labels, group.category);
        const headingId = `creators-${runId}-${group.category}`;
        return (
          <section
            key={group.category}
            aria-labelledby={headingId}
            className="space-y-3"
          >
            <h5
              id={headingId}
              className="flex items-center gap-2 text-sm font-semibold text-ink"
            >
              {label}
              <span
                className="font-mono text-xs font-normal text-ink-muted"
                data-numeric
              >
                {group.candidates.length}
              </span>
            </h5>
            {group.candidates.length === 0 ? (
              <EmptyLine>{emptyText}</EmptyLine>
            ) : (
              <ul className="space-y-4">
                {group.candidates.map((candidate) => (
                  <CandidateCard
                    key={candidate.candidate_id}
                    runId={runId}
                    candidate={candidate}
                    candidatesArtifactId={artifact?.artifact_id ?? ""}
                    categoryLabel={label}
                    countryName={overview.target_country_name}
                    evidence={evidence}
                    stale={artifact?.stale === true}
                    jobRunning={jobRunning}
                    selected={selectedIds.has(candidate.candidate_id)}
                    onSelectedChange={onSelectedChange}
                  />
                ))}
              </ul>
            )}
          </section>
        );
      })}
    </div>
  );
}

/** Step 2: search for comparable creators and review verified candidates. */
export function CandidateCategories({
  runId,
  overview,
  selectedIds,
  onSelectedChange,
}: CandidateCategoriesProps) {
  const discovery = useStartCreatorDiscovery(runId);
  const { gates, jobs } = overview;
  const artifact = overview.candidates ?? null;
  const running = jobs.discovery.status === "running" || discovery.isPending;
  const anyJobRunning =
    running ||
    jobs.source_role.status === "running" ||
    jobs.outreach_drafts.status === "running";
  const failedCode = jobs.discovery.error_code;
  const failed = jobs.discovery.status === "failed";
  const headingId = `creators-${runId}-step-2`;
  const heading = `Comparable creators in ${overview.target_country_name}`;

  const locked =
    artifact === null &&
    !gates.discovery_allowed &&
    !running &&
    gates.discovery_blocked_code !== "creator_analogs_job_running";

  if (locked) {
    return (
      <section
        aria-labelledby={headingId}
        className="space-y-3"
      >
        <StepHeading
          id={headingId}
          step={2}
          title={heading}
        />
        <EmptyLine>{blockedMessage(gates.discovery_blocked_code)}</EmptyLine>
      </section>
    );
  }

  const blockedNote =
    !gates.discovery_allowed && !running
      ? blockedMessage(gates.discovery_blocked_code)
      : null;

  return (
    <section
      aria-labelledby={headingId}
      className="space-y-4"
    >
      <StepHeading
        id={headingId}
        step={2}
        title={heading}
      />

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button
          onClick={() => discovery.start()}
          disabled={!gates.discovery_allowed || running}
        >
          <Search
            size={16}
            aria-hidden="true"
          />
          {artifact ? "Search again" : "Search comparable creators"}
        </Button>
        <span
          className="font-mono text-xs text-ink-muted"
          data-numeric
        >
          {gates.discovery_attempts_used} of {gates.discovery_attempts_max}{" "}
          searches used
        </span>
        {blockedNote && (
          <span className="text-sm text-ink-muted">{blockedNote}</span>
        )}
      </div>
      <p className="text-sm text-ink-secondary">{overview.analogy_disclaimer}</p>

      {discovery.error !== null && (
        <p
          role="alert"
          className="text-sm text-danger"
        >
          {describeActionError(
            discovery.error,
            "The search could not be started. Try again.",
          )}
        </p>
      )}

      {running && (
        <LoadingLine>
          Searching public sources and verifying business contacts… this can
          take a few minutes.
        </LoadingLine>
      )}

      {failed && !running && (
        <Notice
          tone="danger"
          role="alert"
          title={
            isUnavailableCode(failedCode)
              ? "Unavailable"
              : "The last search failed"
          }
        >
          <p>{jobErrorMessage(failedCode)}</p>
          {jobs.discovery.error_message && (
            <p className="text-ink-muted">{jobs.discovery.error_message}</p>
          )}
        </Notice>
      )}

      {artifact && (
        <div className={running ? "space-y-4 opacity-60" : "space-y-4"}>
          {running && <Tag>Previous result</Tag>}
          <ResultBanners artifact={artifact} />
          <CategorySections
            runId={runId}
            overview={overview}
            artifact={artifact}
            jobRunning={anyJobRunning}
            selectedIds={selectedIds}
            onSelectedChange={onSelectedChange}
          />
          <LeftOutDetails artifact={artifact} />
        </div>
      )}

      {!artifact && (
        <CategorySections
          runId={runId}
          overview={overview}
          artifact={null}
          jobRunning={anyJobRunning}
          selectedIds={selectedIds}
          onSelectedChange={onSelectedChange}
        />
      )}
    </section>
  );
}
