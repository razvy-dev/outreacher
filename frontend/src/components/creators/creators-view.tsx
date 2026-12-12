"use client";

import { useCallback, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Plus, UsersRound } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { CustomSelect } from "@/components/inputs/custom-select";
import { AddCreatorPanel } from "@/components/creators/add-creator-panel";
import { CreatorCard } from "@/components/creators/creator-card";
import type { CreatorEditValues } from "@/components/creators/creator-edit-form";
import {
  LoadError,
  SettingsSkeleton,
  StatusBanner,
  useSavedFlash,
} from "@/components/settings/settings-ui";
import {
  useCreators,
  useDeleteCreator,
  useUpdateCreator,
} from "@/hooks/use-creators";
import { useOrganizations } from "@/hooks/use-settings";
import { ApiError } from "@/lib/api/api-error";

function mutationMessage(error: unknown, fallback: string): string | null {
  if (!error) return null;
  if (error instanceof ApiError) return error.message || fallback;
  return fallback;
}

/** Influencer roster: every creator the selected organization owns. */
export function CreatorsView() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const organizations = useOrganizations();
  const [adding, setAdding] = useState(false);
  const saved = useSavedFlash();

  const list = organizations.data?.data ?? [];
  const requestedOrg = searchParams.get("org");
  const organization =
    list.find((item) => item.id === requestedOrg) ?? list[0] ?? null;

  const creators = useCreators(organization?.id ?? null);
  const update = useUpdateCreator(organization?.id ?? "");
  const remove = useDeleteCreator(organization?.id ?? "");

  const selectOrganization = useCallback(
    (organizationId: string) => {
      const params = new URLSearchParams(searchParams.toString());
      params.set("org", organizationId);
      router.push(`${pathname}?${params.toString()}`, { scroll: false });
    },
    [pathname, router, searchParams],
  );

  const handleSave = useCallback(
    (creatorId: string, values: CreatorEditValues) => {
      void update
        .updateCreator(creatorId, {
          display_name: values.display_name || null,
          bio: values.bio || null,
          external_url: values.external_url || null,
          contact_email: values.contact_email || null,
          contact_phone: values.contact_phone || null,
        })
        .then(() => saved.flash("Influencer updated."))
        .catch(() => undefined);
    },
    [update, saved],
  );

  const handleDelete = useCallback(
    (creatorId: string) => {
      void remove
        .deleteCreator(creatorId)
        .then(() => saved.flash("Influencer removed."))
        .catch(() => undefined);
    },
    [remove, saved],
  );

  if (organizations.isPending) {
    return <SettingsSkeleton rows={2} />;
  }
  if (organizations.isError) {
    return (
      <LoadError
        what="your organizations"
        onRetry={() => organizations.refetch()}
      />
    );
  }
  if (!organization) {
    return (
      <StatusBanner tone="info">
        <p className="font-semibold text-ink">No organization yet</p>
        <p>Set up your organization first; influencers belong to one.</p>
      </StatusBanner>
    );
  }

  let content;
  if (creators.isPending) {
    content = <SettingsSkeleton rows={3} />;
  } else if (creators.isError) {
    content = (
      <LoadError
        what="influencers"
        onRetry={() => creators.refetch()}
      />
    );
  } else {
    const rows = creators.data ?? [];
    const updateError = mutationMessage(
      update.error,
      "Could not save the influencer.",
    );
    const deleteError = mutationMessage(
      remove.error,
      "Could not remove the influencer.",
    );
    content = (
      <>
        {rows.length === 0 && !adding ? (
          <StatusBanner tone="info">
            <p className="font-semibold text-ink">No influencers yet</p>
            <p>
              Look up a creator by their exact platform handle to add them with
              their live audience stats and public contact details.
            </p>
          </StatusBanner>
        ) : (
          <ul
            aria-label="Influencers"
            className="space-y-3"
          >
            {rows.map((creator) => (
              <CreatorCard
                key={creator.id}
                creator={creator}
                isSaving={update.isSaving}
                isDeleting={remove.isDeleting}
                actionError={updateError ?? deleteError}
                onSave={handleSave}
                onDelete={handleDelete}
              />
            ))}
          </ul>
        )}
      </>
    );
  }

  return (
    <div className="mx-auto w-full max-w-5xl space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex items-center gap-3">
          <span className="material-glass flex h-11 w-11 items-center justify-center rounded-xl border border-border-subtle">
            <UsersRound
              size={20}
              aria-hidden="true"
              className="text-brand"
            />
          </span>
          <div>
            <h1 className="text-2xl font-semibold text-ink">Influencers</h1>
            <p className="text-sm text-ink-secondary">
              Creators owned by {organization.name}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {list.length > 1 && (
            <label className="flex items-center gap-2 text-sm font-semibold text-ink-secondary">
              Organization
              <CustomSelect
                aria-label="Organization"
                value={organization.id}
                onChange={selectOrganization}
                options={list.map((item) => ({
                  value: item.id,
                  label: item.name,
                }))}
              />
            </label>
          )}
          <Button
            variant={adding ? "ghost" : "primary"}
            onClick={() => setAdding((current) => !current)}
          >
            <Plus
              size={15}
              aria-hidden="true"
            />
            {adding ? "Close" : "Add influencer"}
          </Button>
        </div>
      </header>

      {saved.message && (
        <StatusBanner tone="success">{saved.message}</StatusBanner>
      )}

      {adding && (
        <AddCreatorPanel
          organizationId={organization.id}
          onAdded={() => {
            setAdding(false);
            saved.flash("Influencer added.");
          }}
          onCancel={() => setAdding(false)}
        />
      )}

      {content}
    </div>
  );
}
