"use client";

import { useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { CampaignCalendar } from "@/components/campaigns/campaign-calendar";
import {
  CampaignForm,
  type CampaignFormValues,
} from "@/components/campaigns/campaign-form";

export default function NewCampaignPage() {
  // Step 1 collects the details; step 2 shows the campaign calendar.
  const [campaign, setCampaign] = useState<CampaignFormValues | null>(null);
  const [draft, setDraft] = useState<CampaignFormValues | undefined>();

  if (campaign) {
    return (
      <div className="mx-auto w-full max-w-5xl space-y-6">
        <header className="space-y-3">
          <Button
            variant="ghost"
            onClick={() => {
              setDraft(campaign);
              setCampaign(null);
            }}
          >
            <ArrowLeft
              size={16}
              aria-hidden="true"
            />
            Edit details
          </Button>
          <div className="space-y-1">
            <p className="text-sm font-medium text-brand">Step 2 of 2</p>
            <h1 className="text-3xl font-semibold text-ink">
              Plan your campaign
            </h1>
            <p className="text-ink-secondary">
              Everything you add to a day stays on this page for now: campaigns
              aren&apos;t stored yet.
            </p>
          </div>
        </header>
        <CampaignCalendar
          key={`${campaign.startDate}-${campaign.endDate}`}
          name={campaign.name}
          startDate={campaign.startDate}
          endDate={campaign.endDate}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto w-full max-w-2xl space-y-6">
      <header className="space-y-1">
        <p className="text-sm font-medium text-brand">Step 1 of 2</p>
        <h1 className="text-3xl font-semibold text-ink">New campaign</h1>
        <p className="text-ink-secondary">
          Name your campaign and choose when it runs.
        </p>
      </header>
      <CampaignForm
        initialValues={draft}
        onSubmit={setCampaign}
      />
    </div>
  );
}
