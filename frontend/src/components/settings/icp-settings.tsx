"use client";

import { useMemo, useState, type ReactNode } from "react";
import { ArrowLeft, Pencil, Plus, Trash2, Users } from "lucide-react";
import { Button } from "@/components/buttons/button";
import {
  IcpForm,
  icpToFormState,
  PLATFORM_OPTIONS,
  PURCHASING_POWER_OPTIONS,
} from "@/components/setup/icp-form";
import {
  LoadError,
  PanelHeader,
  SettingsSkeleton,
  StatusBanner,
  useSavedFlash,
} from "@/components/settings/settings-ui";
import {
  useIcpMutations,
  useLookupOptions,
  useOrganizationIcps,
} from "@/hooks/use-settings";
import { ApiError } from "@/lib/api/api-error";
import type {
  IcpCreate,
  IcpPublic,
  OrganizationPublic,
} from "@/lib/api/generated/types.gen";

export const NEW_ICP = "new";

type IcpSettingsProps = {
  organization: OrganizationPublic;
  /** `null` for the list, `NEW_ICP` for the create form, or an ICP id. */
  selectedIcp: string | null;
  onSelectIcp: (icp: string | null) => void;
  onDirtyChange: (dirty: boolean) => void;
};

export function IcpSettings({
  organization,
  selectedIcp,
  onSelectIcp,
  onDirtyChange,
}: IcpSettingsProps) {
  const icps = useOrganizationIcps(organization.id);
  const mutations = useIcpMutations();
  const saved = useSavedFlash();
  const list = icps.data?.data ?? [];

  if (icps.isPending) {
    return (
      <div className="space-y-6">
        <IcpHeader />
        <SettingsSkeleton rows={2} />
      </div>
    );
  }
  if (icps.isError) {
    return (
      <div className="space-y-6">
        <IcpHeader />
        <LoadError
          what="the ICPs"
          onRetry={() => icps.refetch()}
        />
      </div>
    );
  }

  if (selectedIcp === NEW_ICP) {
    return (
      <IcpEditor
        key="new"
        organization={organization}
        icp={null}
        mutations={mutations}
        onBack={() => onSelectIcp(null)}
        onCreated={(created) => {
          onDirtyChange(false);
          saved.flash(`“${icpLabel(created)}” was added.`);
          onSelectIcp(null);
        }}
        onDeleted={() => undefined}
        onDirtyChange={onDirtyChange}
      />
    );
  }

  if (selectedIcp) {
    const icp = list.find((item) => item.id === selectedIcp);
    if (!icp) {
      return (
        <div className="space-y-6">
          <IcpHeader />
          <StatusBanner tone="danger">
            <p className="font-semibold text-ink">This ICP no longer exists.</p>
            <p>It may have been deleted.</p>
            <div className="pt-2">
              <Button
                variant="secondary"
                onClick={() => onSelectIcp(null)}
              >
                Back to all ICPs
              </Button>
            </div>
          </StatusBanner>
        </div>
      );
    }
    return (
      <IcpEditor
        key={icp.id}
        organization={organization}
        icp={icp}
        mutations={mutations}
        onBack={() => onSelectIcp(null)}
        onCreated={() => undefined}
        onDeleted={(deleted) => {
          onDirtyChange(false);
          saved.flash(`“${icpLabel(deleted)}” was deleted.`);
          onSelectIcp(null);
        }}
        onDirtyChange={onDirtyChange}
      />
    );
  }

  return (
    <div className="space-y-6">
      <IcpHeader
        action={
          list.length > 0 && (
            <Button onClick={() => onSelectIcp(NEW_ICP)}>
              <Plus
                size={16}
                aria-hidden="true"
              />
              New ICP
            </Button>
          )
        }
      />
      {saved.message && (
        <StatusBanner tone="success">{saved.message}</StatusBanner>
      )}
      {list.length === 0 ? (
        <section className="material-glass flex flex-col items-center gap-4 rounded-2xl border border-border-subtle px-6 py-12 text-center">
          <span className="flex size-12 items-center justify-center rounded-full bg-surface-strong/60 text-brand">
            <Users
              size={22}
              aria-hidden="true"
            />
          </span>
          <div className="space-y-1">
            <h3 className="text-lg font-semibold text-ink">No ICPs yet</h3>
            <p className="max-w-sm text-sm text-ink-secondary">
              Describe the customers you want to reach. You can add as many
              profiles as you sell to.
            </p>
          </div>
          <Button onClick={() => onSelectIcp(NEW_ICP)}>
            <Plus
              size={16}
              aria-hidden="true"
            />
            Add your first ICP
          </Button>
        </section>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2">
          {list.map((icp) => (
            <li key={icp.id}>
              <IcpCard
                icp={icp}
                onEdit={() => onSelectIcp(icp.id)}
              />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function IcpHeader({ action }: { action?: ReactNode }) {
  return (
    <PanelHeader
      title="Ideal customer profiles"
      description="Each ICP describes one group of customers. Campaigns are written for a specific ICP."
      action={action}
    />
  );
}

function icpLabel(icp: Pick<IcpPublic, "name">): string {
  return icp.name?.trim() || "Untitled ICP";
}

function ageRange(icp: IcpPublic): string | null {
  const min = icp.age_min ?? null;
  const max = icp.age_max ?? null;
  if (min !== null && max !== null) return `${min}–${max} years`;
  if (min !== null) return `${min}+ years`;
  if (max !== null) return `Up to ${max} years`;
  return null;
}

function IcpCard({ icp, onEdit }: { icp: IcpPublic; onEdit: () => void }) {
  const power =
    icp.purchasing_power && icp.purchasing_power !== "unknown"
      ? PURCHASING_POWER_OPTIONS.find(
          (option) => option.value === icp.purchasing_power,
        )?.label
      : null;
  const facts = [
    ageRange(icp),
    power ? `${power} purchasing power` : null,
  ].filter((fact): fact is string => Boolean(fact));
  const platforms = (icp.platforms ?? []).map(
    (platform) =>
      PLATFORM_OPTIONS.find((option) => option.value === platform)?.label ??
      platform,
  );
  const interests = icp.interests ?? [];

  return (
    <button
      type="button"
      onClick={onEdit}
      aria-label={`Edit ${icpLabel(icp)}`}
      className="material-glass group flex h-full w-full cursor-pointer flex-col gap-4 rounded-2xl border border-border-subtle p-5 text-left transition-colors hover:border-brand/60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
    >
      <div className="flex w-full items-start justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <h3
            className={`truncate text-base font-semibold ${
              icp.name ? "text-ink" : "text-ink-muted italic"
            }`}
          >
            {icpLabel(icp)}
          </h3>
          <p className="text-sm text-ink-secondary">
            {facts.length > 0 ? facts.join(" · ") : "No demographics yet"}
          </p>
        </div>
        <Pencil
          size={16}
          aria-hidden="true"
          className="mt-1 shrink-0 text-ink-muted transition-colors group-hover:text-brand"
        />
      </div>

      {(platforms.length > 0 || interests.length > 0) && (
        <ul className="flex flex-wrap gap-2">
          {platforms.map((platform) => (
            <li
              key={`p-${platform}`}
              className="rounded-full border border-brand/40 px-2.5 py-0.5 text-xs font-medium text-ink"
            >
              {platform}
            </li>
          ))}
          {interests.slice(0, 3).map((interest) => (
            <li
              key={`i-${interest}`}
              className="max-w-40 truncate rounded-full bg-surface-strong/60 px-2.5 py-0.5 text-xs text-ink-secondary"
            >
              {interest}
            </li>
          ))}
          {interests.length > 3 && (
            <li className="px-1 py-0.5 text-xs text-ink-muted">
              +{interests.length - 3} more
            </li>
          )}
        </ul>
      )}
    </button>
  );
}

type IcpEditorProps = {
  organization: OrganizationPublic;
  icp: IcpPublic | null;
  mutations: ReturnType<typeof useIcpMutations>;
  onBack: () => void;
  onCreated: (icp: IcpPublic) => void;
  onDeleted: (icp: IcpPublic) => void;
  onDirtyChange: (dirty: boolean) => void;
};

function IcpEditor({
  organization,
  icp,
  mutations,
  onBack,
  onCreated,
  onDeleted,
  onDirtyChange,
}: IcpEditorProps) {
  const saved = useSavedFlash();
  const [version, setVersion] = useState(0);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const languages = useLookupOptions("languages", icp?.language_glottocodes ?? []);
  const occupations = useLookupOptions("industries", icp?.occupation_codes ?? []);
  const isLoading = languages.isLoading || occupations.isLoading;

  const initialState = useMemo(
    () =>
      icp ? icpToFormState(icp, languages.options, occupations.options) : undefined,
    [icp, languages.options, occupations.options],
  );

  const handleSubmit = async (payload: Omit<IcpCreate, "organization_id">) => {
    if (icp) {
      await mutations.updateIcp(icp.id, payload);
      onDirtyChange(false);
      setVersion((current) => current + 1);
      saved.flash("Changes saved.");
      return;
    }
    const created = await mutations.createIcp({
      ...payload,
      organization_id: organization.id,
    });
    onCreated(created);
  };

  const handleDelete = async () => {
    if (!icp) return;
    setDeleteError(null);
    try {
      await mutations.deleteIcp(icp.id);
      onDeleted(icp);
    } catch (error) {
      setDeleteError(
        error instanceof ApiError
          ? error.message
          : "Unable to delete the ICP. Try again.",
      );
    }
  };

  return (
    <div className="space-y-6">
      <Button
        variant="ghost"
        onClick={onBack}
      >
        <ArrowLeft
          size={16}
          aria-hidden="true"
        />
        All ICPs
      </Button>

      <PanelHeader
        title={icp ? icpLabel(icp) : "New ICP"}
        description={
          icp
            ? "Edit this customer profile."
            : "Describe one more group of customers you want to reach."
        }
      />

      {saved.message && (
        <StatusBanner tone="success">{saved.message}</StatusBanner>
      )}

      {isLoading ? (
        <SettingsSkeleton rows={3} />
      ) : (
        <IcpForm
          key={`${icp?.id ?? "new"}-${version}`}
          organizationName={organization.name}
          mode={icp ? "edit" : "create"}
          initialState={initialState}
          isSaving={mutations.isSaving}
          submitLabel={icp ? undefined : "Add ICP"}
          onSubmit={handleSubmit}
          onDirtyChange={onDirtyChange}
        />
      )}

      {icp && (
        <section
          aria-labelledby="icp-danger-zone"
          className="space-y-3 rounded-2xl border border-danger/40 p-5"
        >
          <div className="space-y-1">
            <h3
              id="icp-danger-zone"
              className="text-base font-semibold text-ink"
            >
              Delete this ICP
            </h3>
            <p className="text-sm text-ink-secondary">
              This can&apos;t be undone.
            </p>
          </div>
          {confirmDelete ? (
            <div
              role="group"
              aria-label="Confirm deletion"
              className="flex flex-wrap items-center gap-3"
            >
              <span className="text-sm font-medium text-ink">
                Delete “{icpLabel(icp)}”?
              </span>
              <button
                type="button"
                onClick={handleDelete}
                disabled={mutations.isDeleting}
                className="ui-button bg-danger text-white hover:opacity-90 disabled:opacity-60"
              >
                {mutations.isDeleting ? "Deleting…" : "Yes, delete"}
              </button>
              <Button
                variant="secondary"
                onClick={() => setConfirmDelete(false)}
                disabled={mutations.isDeleting}
              >
                Cancel
              </Button>
            </div>
          ) : (
            <Button
              variant="secondary"
              onClick={() => setConfirmDelete(true)}
            >
              <Trash2
                size={16}
                aria-hidden="true"
              />
              Delete ICP
            </Button>
          )}
          {deleteError && (
            <p
              role="alert"
              className="text-sm text-danger"
            >
              {deleteError}
            </p>
          )}
        </section>
      )}
    </div>
  );
}
