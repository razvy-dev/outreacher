"use client";

import { CandidateAnalogsSection } from "@/components/campaigns/workflow/creators/candidate-analogs-section";
import { OutreachDraftsPanel } from "@/components/campaigns/workflow/creators/outreach-drafts-panel";
import { SourceRoleCard } from "@/components/campaigns/workflow/creators/source-role-card";
import { LoadingLine } from "@/components/campaigns/workflow/workflow-ui";
import { useCreatorAnalogsOverview } from "@/hooks/use-creator-analogs";

export function CreatorsAnalogsPanel({ runId }: { runId: string }) {
  const overview = useCreatorAnalogsOverview(runId);

  if (overview.isPending) {
    return <LoadingLine>Se încarcă datele pentru creatori…</LoadingLine>;
  }

  if (overview.isError) {
    return (
      <p role="alert" className="text-sm text-danger">
        Nu s-au putut încărca recomandările de creatori pentru acest run.
      </p>
    );
  }

  const data = overview.data;
  const roleConfirmed = data.source_role?.status === "confirmed";
  const hasEligibleCandidates = (data.candidates?.total_eligible ?? 0) > 0;

  return (
    <div className="space-y-6">
      <SourceRoleCard runId={runId} sourceRole={data.source_role} />
      <CandidateAnalogsSection
        runId={runId}
        roleConfirmed={roleConfirmed}
        candidatesPayload={data.candidates}
        scoresPayload={data.scores}
      />
      <OutreachDraftsPanel
        runId={runId}
        draftsPayload={data.outreach_drafts}
        hasEligibleCandidates={hasEligibleCandidates}
      />
    </div>
  );
}
