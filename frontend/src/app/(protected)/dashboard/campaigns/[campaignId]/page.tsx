"use client";

import { Suspense } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { CampaignInternationalizationPanel } from "@/components/campaigns/campaign-internationalization-panel";
import { CampaignWizard } from "@/components/campaigns/campaign-wizard";
import { CampaignWorkflowRuns } from "@/components/campaigns/workflow/campaign-workflow-runs";
import { isCampaignId } from "@/hooks/use-campaigns";

function EditCampaign() {
  const params = useParams<{ campaignId: string }>();
  const searchParams = useSearchParams();
  // `?step=4` is used right after a campaign is first saved. Legacy `?step=3`
  // links from the previous four-step flow meant the same schedule step.
  const stepParam = searchParams.get("step");
  const initialStep = stepParam === "4" || stepParam === "3" ? 4 : 1;
  return (
    <div className="space-y-12">
      <CampaignWizard
        campaignId={params.campaignId}
        initialStep={initialStep}
      />
      {isCampaignId(params.campaignId) && (
        <CampaignInternationalizationPanel campaignId={params.campaignId} />
      )}
      {isCampaignId(params.campaignId) && (
        <CampaignWorkflowRuns campaignId={params.campaignId} />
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
