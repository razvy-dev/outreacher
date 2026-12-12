"use client";

import { Suspense } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { CampaignWizard } from "@/components/campaigns/campaign-wizard";

function EditCampaign() {
  const params = useParams<{ campaignId: string }>();
  const searchParams = useSearchParams();
  // `?step=4` is used right after a campaign is first saved. Legacy `?step=3`
  // links from the previous four-step flow meant the same schedule step.
  const stepParam = searchParams.get("step");
  const initialStep = stepParam === "4" || stepParam === "3" ? 4 : 1;
  return (
    <CampaignWizard
      campaignId={params.campaignId}
      initialStep={initialStep}
    />
  );
}

export default function EditCampaignPage() {
  return (
    <Suspense fallback={null}>
      <EditCampaign />
    </Suspense>
  );
}
