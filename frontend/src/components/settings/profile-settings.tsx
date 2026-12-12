"use client";

import { useMemo, useState } from "react";
import { ProfileForm, type ProfileFormState } from "@/components/setup/profile-form";
import {
  LoadError,
  PanelHeader,
  SettingsSkeleton,
  StatusBanner,
  useSavedFlash,
} from "@/components/settings/settings-ui";
import {
  useLookupOptions,
  useOrganizationProfile,
  useSaveProfileSettings,
} from "@/hooks/use-settings";
import type {
  OrganizationProfileCreate,
  OrganizationPublic,
} from "@/lib/api/generated/types.gen";

type ProfileSettingsProps = {
  organization: OrganizationPublic;
  onDirtyChange: (dirty: boolean) => void;
};

export function ProfileSettings({
  organization,
  onDirtyChange,
}: ProfileSettingsProps) {
  const { query, profile, isLoading, isError } = useOrganizationProfile(
    organization.id,
  );
  const { saveProfile, isSaving } = useSaveProfileSettings(organization.id);
  const markets = useLookupOptions("markets", profile?.market_ids ?? []);
  const saved = useSavedFlash();
  const [version, setVersion] = useState(0);

  const initialState = useMemo<ProfileFormState>(
    () => ({
      description: profile?.description ?? "",
      positioning: profile?.positioning ?? "",
      markets: markets.options,
    }),
    [profile?.description, profile?.positioning, markets.options],
  );

  const handleSubmit = async (payload: OrganizationProfileCreate) => {
    const existed = profile !== null;
    await saveProfile(payload, existed);
    onDirtyChange(false);
    setVersion((current) => current + 1);
    saved.flash(existed ? "Profile saved." : "Profile created.");
  };

  let body;
  if (isLoading || (profile && markets.isLoading)) {
    body = <SettingsSkeleton rows={2} />;
  } else if (isError) {
    body = (
      <LoadError
        what="the profile"
        onRetry={() => query.refetch()}
      />
    );
  } else {
    body = (
      <>
        {!profile && (
          <StatusBanner tone="info">
            <p className="font-semibold text-ink">No profile yet</p>
            <p>Fill it in below to create it.</p>
          </StatusBanner>
        )}
        <ProfileForm
          key={`${organization.id}-${version}`}
          organizationName={organization.name}
          mode={profile ? "edit" : "create"}
          initialState={initialState}
          isSaving={isSaving}
          onSubmit={handleSubmit}
          onDirtyChange={onDirtyChange}
        />
      </>
    );
  }

  return (
    <div className="space-y-6">
      <PanelHeader
        title="Profile"
        description="How the organization describes itself and the markets it targets."
      />
      {saved.message && (
        <StatusBanner tone="success">{saved.message}</StatusBanner>
      )}
      {body}
    </div>
  );
}
