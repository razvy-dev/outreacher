"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import type { ReactNode } from "react";
import { CheckCircle2 } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { IcpForm } from "@/components/setup/icp-form";
import {
  isOrganizationId,
  useOrganizationIcp,
  useSaveIcp,
  useSetupOrganization,
} from "@/hooks/use-icp-setup";

function Notice({
  tone = "default",
  title,
  children,
}: {
  tone?: "default" | "success" | "danger";
  title: string;
  children?: ReactNode;
}) {
  const toneClass = {
    default: "text-ink",
    success: "text-success",
    danger: "text-danger",
  }[tone];
  return (
    <section
      role={tone === "danger" ? "alert" : "status"}
      className="material-glass space-y-4 rounded-2xl border border-border-subtle p-6"
    >
      <h2
        className={`flex items-center gap-2 text-lg font-semibold ${toneClass}`}
      >
        {tone === "success" && (
          <CheckCircle2
            size={20}
            aria-hidden="true"
          />
        )}
        {title}
      </h2>
      {children}
    </section>
  );
}

function LinkButton({
  href,
  children,
}: {
  href: string;
  children: ReactNode;
}) {
  return (
    <Link
      href={href}
      className="ui-button ui-button-primary"
    >
      {children}
    </Link>
  );
}

export default function IcpSetupPage() {
  const params = useParams<{ organizationId: string }>();
  const organizationId = params.organizationId;

  const organization = useSetupOrganization(organizationId);
  const { query: icpList, icp: existingIcp } = useOrganizationIcp(organizationId);
  const { saveIcp, isSaving, isSaved } = useSaveIcp();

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

  if (isSaved) {
    return (
      <Notice
        tone="success"
        title="ICP saved"
      >
        <p className="text-sm text-ink-secondary">
          Your ideal customer profile is stored. The product step comes next;
          until it&apos;s available you can continue to your dashboard.
        </p>
        <LinkButton href="/dashboard">Go to dashboard</LinkButton>
      </Notice>
    );
  }

  if (organization.isPending || icpList.isPending) {
    return (
      <p
        role="status"
        className="text-ink-secondary"
      >
        Loading…
      </p>
    );
  }

  if (icpList.isError) {
    return (
      <Notice
        tone="danger"
        title="Unable to load your ICP"
      >
        <Button
          onClick={() => void icpList.refetch()}
          disabled={icpList.isFetching}
        >
          {icpList.isFetching ? "Retrying…" : "Try again"}
        </Button>
      </Notice>
    );
  }

  if (existingIcp) {
    return (
      <Notice
        tone="success"
        title="ICP already defined"
      >
        <p className="text-sm text-ink-secondary">
          {organization.data.name} already has an ideal customer profile, so
          there&apos;s nothing more to do on this step.
        </p>
        <LinkButton href="/dashboard">Go to dashboard</LinkButton>
      </Notice>
    );
  }

  return (
    <IcpForm
      organizationName={organization.data.name}
      isSaving={isSaving}
      onSubmit={(payload) =>
        saveIcp({ ...payload, organization_id: organizationId })
      }
    />
  );
}
