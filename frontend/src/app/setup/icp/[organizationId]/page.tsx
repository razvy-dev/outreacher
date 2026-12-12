"use client";

import { useState } from "react";
import { useParams } from "next/navigation";
import { Plus, Users } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { IcpForm } from "@/components/setup/icp-form";
import { LinkButton, Notice } from "@/components/setup/setup-ui";
import { StatusBanner } from "@/components/settings/settings-ui";
import { isOrganizationId, useSetupOrganization } from "@/hooks/use-icp-setup";
import { useIcpMutations, useOrganizationIcps } from "@/hooks/use-settings";
import type { IcpPublic } from "@/lib/api/generated/types.gen";

function icpSummary(icp: IcpPublic): string {
  const min = icp.age_min ?? null;
  const max = icp.age_max ?? null;
  if (min !== null && max !== null) return `${min}–${max} years`;
  if (min !== null) return `${min}+ years`;
  if (max !== null) return `Up to ${max} years`;
  return "No age range";
}

export default function IcpSetupPage() {
  const params = useParams<{ organizationId: string }>();
  const organizationId = params.organizationId;
  const validId = isOrganizationId(organizationId);

  const organization = useSetupOrganization(organizationId);
  const icps = useOrganizationIcps(validId ? organizationId : "");
  const { createIcp, isSaving } = useIcpMutations();
  // `null`: follow the default (form when there are no ICPs yet).
  const [showForm, setShowForm] = useState<boolean | null>(null);
  const [lastAdded, setLastAdded] = useState<string | null>(null);

  if (!validId || organization.isError) {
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

  if (organization.isPending || icps.isPending) {
    return (
      <p
        role="status"
        className="text-ink-secondary"
      >
        Loading…
      </p>
    );
  }

  if (icps.isError) {
    return (
      <Notice
        tone="danger"
        title="Unable to load your ICPs"
      >
        <Button
          onClick={() => void icps.refetch()}
          disabled={icps.isFetching}
        >
          {icps.isFetching ? "Retrying…" : "Try again"}
        </Button>
      </Notice>
    );
  }

  const list = icps.data.data;
  const formVisible = showForm ?? list.length === 0;

  return (
    <div className="space-y-6">
      {lastAdded && !formVisible && (
        <StatusBanner tone="success">
          “{lastAdded}” was added. Add another group of customers, or finish
          the setup.
        </StatusBanner>
      )}

      {list.length > 0 && (
        <section
          aria-labelledby="icp-list-heading"
          className="material-glass space-y-3 rounded-2xl border border-border-subtle p-5"
        >
          <h2
            id="icp-list-heading"
            className="flex items-center gap-2 text-base font-semibold text-ink"
          >
            <Users
              size={18}
              aria-hidden="true"
              className="text-brand"
            />
            Your ICPs ({list.length})
          </h2>
          <ul className="divide-y divide-border-subtle">
            {list.map((icp) => (
              <li
                key={icp.id}
                className="flex items-center justify-between gap-3 py-2 text-sm"
              >
                <span
                  className={`truncate font-medium ${
                    icp.name ? "text-ink" : "italic text-ink-muted"
                  }`}
                >
                  {icp.name?.trim() || "Untitled ICP"}
                </span>
                <span className="shrink-0 text-ink-muted">
                  {icpSummary(icp)}
                </span>
              </li>
            ))}
          </ul>
          <p className="text-xs text-ink-muted">
            You can edit or delete them later in Settings.
          </p>
        </section>
      )}

      {formVisible ? (
        <div className="space-y-4">
          {list.length > 0 && (
            <h2 className="text-lg font-semibold text-ink">Add another ICP</h2>
          )}
          <IcpForm
            key={list.length}
            organizationName={organization.data.name}
            isSaving={isSaving}
            submitLabel={list.length > 0 ? "Add ICP" : "Save ICP"}
            onSubmit={async (payload) => {
              const created = await createIcp({
                ...payload,
                organization_id: organizationId,
              });
              setLastAdded(created.name?.trim() || "Untitled ICP");
              setShowForm(false);
            }}
          />
          {list.length > 0 && (
            <Button
              variant="ghost"
              onClick={() => setShowForm(false)}
              disabled={isSaving}
            >
              Cancel
            </Button>
          )}
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant="secondary"
            onClick={() => {
              setLastAdded(null);
              setShowForm(true);
            }}
          >
            <Plus
              size={16}
              aria-hidden="true"
            />
            Add another ICP
          </Button>
          <LinkButton href="/dashboard">Finish setup</LinkButton>
        </div>
      )}
    </div>
  );
}
