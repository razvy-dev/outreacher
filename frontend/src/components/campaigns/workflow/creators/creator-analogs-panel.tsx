"use client";

import { useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { CandidateCategories } from "@/components/campaigns/workflow/creators/candidate-categories";
import { Notice } from "@/components/campaigns/workflow/creators/notice";
import { OutreachDraftsPanel } from "@/components/campaigns/workflow/creators/outreach-drafts-panel";
import { SourceRoleCard } from "@/components/campaigns/workflow/creators/source-role-card";
import {
  StaleNoticeContext,
  type StaleNoticeValue,
} from "@/components/campaigns/workflow/creators/stale-notice";
import {
  LoadingLine,
  PanelHeading,
} from "@/components/campaigns/workflow/workflow-ui";
import { apiErrorStatus } from "@/components/campaigns/workflow/workflow-utils";
import { useCreatorAnalogs } from "@/hooks/use-creator-analogs";

/**
 * Bonus: possible local analogs of the source campaign's creator. Three steps
 * in order: confirm the source role, review verified candidates, review
 * drafts. This panel never sends email or direct messages.
 */
export function CreatorAnalogsPanel({
  runId,
  countryName,
}: {
  runId: string;
  countryName: string;
}) {
  const analogs = useCreatorAnalogs(runId);
  /* Selection lives here so step 2 can pick and step 3 can generate. */
  const [selectedIds, setSelectedIds] = useState<ReadonlySet<string>>(
    () => new Set<string>(),
  );

  const [stale, setStale] = useState(false);
  const staleNotice = useMemo<StaleNoticeValue>(
    () => ({
      notifyStale: () => setStale(true),
      clearStale: () => setStale(false),
    }),
    [],
  );

  function changeSelected(candidateId: string, selected: boolean) {
    setSelectedIds((previous) => {
      const next = new Set(previous);
      if (selected) {
        next.add(candidateId);
      } else {
        next.delete(candidateId);
      }
      return next;
    });
  }

  const heading = (
    <PanelHeading
      title="Comparable creators"
      description="Bonus: find possible local analogs of the source campaign's creator. Results are possible analogs, not perfect equivalents."
    />
  );

  let body;
  if (analogs.isPending) {
    body = <LoadingLine>Loading comparable creators…</LoadingLine>;
  } else if (analogs.isError) {
    body = (
      <div
        role="alert"
        className="space-y-3"
      >
        <p className="text-sm text-danger">
          {apiErrorStatus(analogs.error) === 404
            ? "This run is no longer available to your organization."
            : `Comparable creators for ${countryName} could not be loaded.`}
        </p>
        <Button
          variant="secondary"
          onClick={() => void analogs.refetch()}
        >
          <RefreshCw
            size={16}
            aria-hidden="true"
          />
          Retry
        </Button>
      </div>
    );
  } else {
    body = (
      <div className="space-y-8">
        <SourceRoleCard
          runId={runId}
          overview={analogs.data}
        />
        <CandidateCategories
          runId={runId}
          overview={analogs.data}
          selectedIds={selectedIds}
          onSelectedChange={changeSelected}
        />
        <OutreachDraftsPanel
          runId={runId}
          overview={analogs.data}
          selectedIds={selectedIds}
        />
      </div>
    );
  }

  return (
    <section
      id="workflow-creators"
      aria-label="Comparable creators"
      className="scroll-mt-6 space-y-6"
    >
      {heading}
      {stale && (
        <Notice
          tone="warning"
          title="This changed in another tab. Reloaded."
        >
          <p>Your last change was not saved. Review the latest version.</p>
          <Button
            variant="ghost"
            onClick={() => setStale(false)}
          >
            Dismiss
          </Button>
        </Notice>
      )}
      <StaleNoticeContext.Provider value={staleNotice}>
        {body}
      </StaleNoticeContext.Provider>
    </section>
  );
}
