"use client";

import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { ProfileForm } from "@/components/setup/profile-form";
import { LinkButton, Notice } from "@/components/setup/setup-ui";
import { isOrganizationId, useSetupOrganization } from "@/hooks/use-icp-setup";
import { useSaveOrganizationProfile } from "@/hooks/use-profile-setup";
import { ApiError } from "@/lib/api/api-error";
import type { OrganizationProfileCreate } from "@/lib/api/generated/types.gen";

export default function ProfileSetupPage() {
  const params = useParams<{ organizationId: string }>();
  const organizationId = params.organizationId;
  const router = useRouter();
  const [alreadyExists, setAlreadyExists] = useState(false);

  const organization = useSetupOrganization(organizationId);
  const { saveProfile, isSaving, isSaved } =
    useSaveOrganizationProfile(organizationId);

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
        title="Profile already defined"
      >
        <p className="text-sm text-ink-secondary">
          {organization.data.name} already has a profile, so there&apos;s
          nothing more to do on this step.
        </p>
        <LinkButton href={`/setup/brand/${organizationId}`}>
          Continue to brand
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
        Profile saved. Taking you to the next step…
      </p>
    );
  }

  const handleSubmit = async (payload: OrganizationProfileCreate) => {
    try {
      await saveProfile(payload);
    } catch (error) {
      // 409: this organization already has a profile (resume support).
      if (error instanceof ApiError && error.status === 409) {
        setAlreadyExists(true);
        return;
      }
      throw error;
    }
    router.push(`/setup/brand/${organizationId}`);
  };

  return (
    <ProfileForm
      organizationName={organization.data.name}
      isSaving={isSaving}
      onSubmit={handleSubmit}
    />
  );
}
