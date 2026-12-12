"use client";

import { useMemo, useState } from "react";
import {
  OrganizationForm,
  type OrganizationFormState,
} from "@/components/setup/organization-form";
import {
  PanelHeader,
  SettingsSkeleton,
  StatusBanner,
  useSavedFlash,
} from "@/components/settings/settings-ui";
import { useLookupOptions, useUpdateOrganization } from "@/hooks/use-settings";
import type {
  OrganizationCreate,
  OrganizationPublic,
} from "@/lib/api/generated/types.gen";

type OrganizationSettingsProps = {
  organization: OrganizationPublic;
  onDirtyChange: (dirty: boolean) => void;
};

export function OrganizationSettings({
  organization,
  onDirtyChange,
}: OrganizationSettingsProps) {
  const { updateOrganization, isSaving } = useUpdateOrganization(
    organization.id,
  );
  const saved = useSavedFlash();
  const [version, setVersion] = useState(0);

  const industry = useLookupOptions("industries", [organization.industry_code]);
  const country = useLookupOptions("countries", [
    organization.home_country_code,
  ]);
  const languageCodes = useMemo(
    () => [
      organization.primary_language_code,
      ...(organization.additional_language_codes ?? []),
    ],
    [
      organization.primary_language_code,
      organization.additional_language_codes,
    ],
  );
  const language = useLookupOptions("languages", languageCodes);
  const isLoading =
    industry.isLoading || country.isLoading || language.isLoading;

  const initialState = useMemo<OrganizationFormState>(
    () => ({
      name: organization.name,
      website: organization.website,
      industries: industry.options,
      countries: country.options,
      languages: languageCodes.flatMap((code) =>
        language.options.filter((option) => option.code === code),
      ),
    }),
    [
      organization.name,
      organization.website,
      industry.options,
      country.options,
      language.options,
      languageCodes,
    ],
  );

  const handleSubmit = async (payload: OrganizationCreate) => {
    await updateOrganization(payload);
    onDirtyChange(false);
    setVersion((current) => current + 1);
    saved.flash("Organization details saved.");
  };

  return (
    <div className="space-y-6">
      <PanelHeader
        title="Organization"
        description="Your company's name, website and where it operates."
      />
      {saved.message && (
        <StatusBanner tone="success">{saved.message}</StatusBanner>
      )}
      {isLoading ? (
        <SettingsSkeleton rows={2} />
      ) : (
        <section className="material-glass rounded-2xl border border-border-subtle p-5 sm:p-6">
          <OrganizationForm
            key={`${organization.id}-${version}`}
            mode="edit"
            initialState={initialState}
            isSaving={isSaving}
            onSubmit={handleSubmit}
            onDirtyChange={onDirtyChange}
          />
        </section>
      )}
    </div>
  );
}
