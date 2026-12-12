"use client";

import { useMemo, useState } from "react";
import {
  BrandForm,
  brandToFormState,
  type BrandFormValues,
} from "@/components/setup/brand-form";
import {
  LoadError,
  PanelHeader,
  SettingsSkeleton,
  StatusBanner,
  useSavedFlash,
} from "@/components/settings/settings-ui";
import {
  useOrganizationBrand,
  useSaveBrandSettings,
} from "@/hooks/use-settings";
import type { OrganizationPublic } from "@/lib/api/generated/types.gen";

type BrandSettingsProps = {
  organization: OrganizationPublic;
  onDirtyChange: (dirty: boolean) => void;
};

export function BrandSettings({
  organization,
  onDirtyChange,
}: BrandSettingsProps) {
  const { query, brand, isLoading, isError } = useOrganizationBrand(
    organization.id,
  );
  const { createBrand, updateBrand, isSaving } = useSaveBrandSettings(
    organization.id,
  );
  const saved = useSavedFlash();
  const [version, setVersion] = useState(0);

  const initialState = useMemo(
    () => (brand ? brandToFormState(brand) : undefined),
    [brand],
  );

  const handleSubmit = async (values: BrandFormValues) => {
    const files = {
      logoFiles: values.logoFiles,
      fontFiles: values.fontFiles,
      brandGuideFile: values.brandGuideFile,
    };
    if (brand) {
      await updateBrand(
        brand.id,
        {
          ...values.brand,
          remove_logo_asset_ids: values.removeLogoAssetIds,
          remove_font_asset_ids: values.removeFontAssetIds,
          remove_brand_guide: values.removeBrandGuide,
        },
        files,
      );
    } else {
      await createBrand(values.brand, files);
    }
    onDirtyChange(false);
    setVersion((current) => current + 1);
    saved.flash(brand ? "Brand saved." : "Brand created.");
  };

  let body;
  if (isLoading) {
    body = <SettingsSkeleton rows={3} />;
  } else if (isError) {
    body = (
      <LoadError
        what="the brand"
        onRetry={() => query.refetch()}
      />
    );
  } else {
    body = (
      <>
        {!brand && (
          <StatusBanner tone="info">
            <p className="font-semibold text-ink">No brand yet</p>
            <p>Fill it in below to create it.</p>
          </StatusBanner>
        )}
        <BrandForm
          key={`${organization.id}-${version}`}
          organizationName={organization.name}
          mode={brand ? "edit" : "create"}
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
        title="Brand"
        description="Voice, visual identity and brand files used for every creative."
      />
      {saved.message && (
        <StatusBanner tone="success">{saved.message}</StatusBanner>
      )}
      {body}
    </div>
  );
}
