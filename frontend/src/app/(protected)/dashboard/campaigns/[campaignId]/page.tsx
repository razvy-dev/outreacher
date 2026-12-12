"use client";

import { Suspense } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { CampaignWizard } from "@/components/campaigns/campaign-wizard";

function EditCampaign() {
  const params = useParams<{ campaignId: string }>();
  const searchParams = useSearchParams();
  // `?step=3` is used right after a campaign is first saved.
  const initialStep = searchParams.get("step") === "3" ? 3 : 1;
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
