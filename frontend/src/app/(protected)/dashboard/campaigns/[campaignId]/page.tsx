"use client";

import { Suspense } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { UsersRound } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { CampaignWizard } from "@/components/campaigns/campaign-wizard";
import { CampaignWorkflowRuns } from "@/components/campaigns/workflow/campaign-workflow-runs";
import { isCampaignId } from "@/hooks/use-campaigns";

function EditCampaign() {
  const params = useParams<{ campaignId: string }>();
  const router = useRouter();
  const searchParams = useSearchParams();
  // `?step=4` is used right after a campaign is first saved. Legacy `?step=3`
  // links from the previous four-step flow meant the same schedule step.
  const stepParam = searchParams.get("step");
  const initialStep = stepParam === "4" || stepParam === "3" ? 4 : 1;
  const hasCampaign = isCampaignId(params.campaignId);

  function openCreatorsSection() {
    router.replace(`/dashboard/campaigns/${params.campaignId}?tab=creators#campaign-workflow-runs`);
    document
      .getElementById("campaign-workflow-runs")
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  return (
    <div className="space-y-12">
      {hasCampaign && (
        <div className="material-glass flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border-subtle px-5 py-3">
          <p className="text-sm text-ink-secondary">
            Recomandările de creatori analogi și ciornele de outreach sunt disponibile pe fiecare workflow run al campaniei.
          </p>
          <Button type="button" variant="secondary" onClick={openCreatorsSection}>
            <UsersRound size={16} aria-hidden="true" />
            Creators & Outreach
          </Button>
        </div>
      )}
      <CampaignWizard
        campaignId={params.campaignId}
        initialStep={initialStep}
      />
      {hasCampaign && (
        <div id="campaign-workflow-runs" className="scroll-mt-6">
          <CampaignWorkflowRuns campaignId={params.campaignId} />
        </div>
      )}
    </div>
  );
}

export default function EditCampaignPage() {
  return (
    <Suspense fallback={null}>
      <EditCampaign />
    </Suspense>
  );
}
