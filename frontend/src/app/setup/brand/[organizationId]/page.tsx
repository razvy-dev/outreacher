"use client";

import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { BrandForm, type BrandFormValues } from "@/components/setup/brand-form";
import { LinkButton, Notice } from "@/components/setup/setup-ui";
import { useSaveBrand } from "@/hooks/use-brand-setup";
import { isOrganizationId, useSetupOrganization } from "@/hooks/use-icp-setup";
import { ApiError } from "@/lib/api/api-error";

export default function BrandSetupPage() {
  const params = useParams<{ organizationId: string }>();
  const organizationId = params.organizationId;
  const router = useRouter();
  const [alreadyExists, setAlreadyExists] = useState(false);

  const organization = useSetupOrganization(organizationId);
  const { saveBrand, isSaving, isSaved } = useSaveBrand();

  if (!isOrganizationId(organizationId) || organization.isError) {
    return (
      <Notice
        tone="danger"
        title="We couldn't find this organization"
      >
        <p className="text-sm text-ink-secondary">
          The link may be wrong, or the organization isn&apos;t yours. Set up
          your organization first, then you&apos;ll be brought back here.
        </p>
        <LinkButton href="/setup/organization">Set up organization</LinkButton>
      </Notice>
    );
  }

  if (organization.isPending) {
    return (
      <p
        role="status"
        className="text-ink-secondary"
      >
        Loading…
      </p>
    );
  }

  if (alreadyExists) {
    return (
      <Notice
        tone="success"
        title="Brand already defined"
      >
        <p className="text-sm text-ink-secondary">
          {organization.data.name} already has a brand, so there&apos;s nothing
          more to do on this step.
        </p>
        <LinkButton href={`/setup/icp/${organizationId}`}>
          Continue to ICP
        </LinkButton>
      </Notice>
    );
  }

  if (isSaved) {
    return (
      <p
        role="status"
        className="text-success"
      >
        Brand saved. Taking you to the next step…
      </p>
    );
  }

  const handleSubmit = async (values: BrandFormValues) => {
    try {
      await saveBrand({
        ...values,
        brand: { ...values.brand, organization_id: organizationId },
      });
    } catch (error) {
      // 409 brand_already_exists: resume support, one brand per organization.
      if (
        error instanceof ApiError &&
        error.payload?.code === "brand_already_exists"
      ) {
        setAlreadyExists(true);
        return;
      }
      throw error;
    }
    router.push(`/setup/icp/${organizationId}`);
  };

  return (
    <BrandForm
      organizationName={organization.data.name}
      isSaving={isSaving}
      onSubmit={handleSubmit}
    />
  );
}
