"use client";

import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Building2, IdCard, Palette, Users } from "lucide-react";
import { CustomSelect } from "@/components/inputs/custom-select";
import { LinkButton } from "@/components/setup/setup-ui";
import { BrandSettings } from "@/components/settings/brand-settings";
import { IcpSettings } from "@/components/settings/icp-settings";
import { OrganizationSettings } from "@/components/settings/organization-settings";
import { ProfileSettings } from "@/components/settings/profile-settings";
import {
  LoadError,
  SettingsSkeleton,
  StatusBanner,
} from "@/components/settings/settings-ui";
import { useOrganizations } from "@/hooks/use-settings";

const TABS = [
  { id: "organization", label: "Organization", short: "Org", icon: Building2 },
  { id: "profile", label: "Profile", short: "Profile", icon: IdCard },
  { id: "brand", label: "Brand", short: "Brand", icon: Palette },
  { id: "icp", label: "ICPs", short: "ICPs", icon: Users },
] as const;

type TabId = (typeof TABS)[number]["id"];

const UNSAVED_MESSAGE =
  "You have unsaved changes. Leave this section and discard them?";

function isTabId(value: string | null): value is TabId {
  return TABS.some((tab) => tab.id === value);
}

export function SettingsView() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const organizations = useOrganizations();
  const [isDirty, setIsDirty] = useState(false);
  // Read synchronously by `navigate`: a panel may clear it and navigate in the
  // same event (e.g. after saving), before the state update re-renders.
  const dirtyRef = useRef(false);
  const markDirty = useCallback((dirty: boolean) => {
    dirtyRef.current = dirty;
    setIsDirty(dirty);
  }, []);
  const tabRefs = useRef<Partial<Record<TabId, HTMLButtonElement | null>>>({});

  const rawTab = searchParams.get("tab");
  const activeTab: TabId = isTabId(rawTab) ? rawTab : "organization";
  const selectedIcp = activeTab === "icp" ? searchParams.get("icp") : null;
  const list = organizations.data?.data ?? [];
  const requestedOrg = searchParams.get("org");
  const organization =
    list.find((item) => item.id === requestedOrg) ?? list[0] ?? null;

  // Warn before closing or reloading the tab with unsaved edits.
  useEffect(() => {
    if (!isDirty) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [isDirty]);

  const navigate = useCallback(
    (changes: { tab?: TabId; org?: string; icp?: string | null }) => {
      if (dirtyRef.current && !window.confirm(UNSAVED_MESSAGE)) return false;
      const params = new URLSearchParams(searchParams.toString());
      if (changes.tab) params.set("tab", changes.tab);
      if (changes.org) params.set("org", changes.org);
      if (changes.icp === undefined && (changes.tab || changes.org)) {
        params.delete("icp");
      } else if (changes.icp === null) {
        params.delete("icp");
      } else if (changes.icp) {
        params.set("icp", changes.icp);
      }
      markDirty(false);
      router.push(`${pathname}?${params.toString()}`, { scroll: false });
      return true;
    },
    [markDirty, pathname, router, searchParams],
  );

  const handleTabKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    const index = TABS.findIndex((tab) => tab.id === activeTab);
    let next: number | null = null;
    if (event.key === "ArrowRight") next = (index + 1) % TABS.length;
    if (event.key === "ArrowLeft") next = (index - 1 + TABS.length) % TABS.length;
    if (event.key === "Home") next = 0;
    if (event.key === "End") next = TABS.length - 1;
    if (next === null) return;
    event.preventDefault();
    const target = TABS[next].id;
    if (navigate({ tab: target })) tabRefs.current[target]?.focus();
  };

  let content;
  if (organizations.isPending) {
    content = <SettingsSkeleton rows={3} />;
  } else if (organizations.isError) {
    content = (
      <LoadError
        what="your organizations"
        onRetry={() => organizations.refetch()}
      />
    );
  } else if (!organization) {
    content = (
      <StatusBanner tone="info">
        <p className="font-semibold text-ink">No organization yet</p>
        <p>Set up your organization first; you can edit everything here later.</p>
        <div className="pt-2">
          <LinkButton href="/setup/organization">Set up organization</LinkButton>
        </div>
      </StatusBanner>
    );
  } else {
    const panelProps = {
      organization,
      onDirtyChange: markDirty,
    };
    content = (
      <>
        <div
          role="tablist"
          aria-label="Settings sections"
          className="material-glass grid grid-cols-4 gap-1 rounded-2xl border border-border-subtle p-1.5"
        >
          {TABS.map((tab) => {
            const selected = tab.id === activeTab;
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                ref={(node) => {
                  tabRefs.current[tab.id] = node;
                }}
                id={`settings-tab-${tab.id}`}
                type="button"
                role="tab"
                aria-selected={selected}
                aria-controls={`settings-panel-${tab.id}`}
                tabIndex={selected ? 0 : -1}
                onClick={() => {
                  if (!selected) navigate({ tab: tab.id });
                  else if (selectedIcp) navigate({ icp: null });
                }}
                onKeyDown={handleTabKeyDown}
                className={`flex min-h-10 min-w-0 cursor-pointer flex-col items-center justify-center gap-1 rounded-xl px-1 py-2 text-xs font-semibold sm:flex-row sm:gap-2 sm:px-4 sm:text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand ${
                  selected
                    ? "bg-brand text-brand-foreground shadow-sm"
                    : "text-ink-secondary hover:bg-surface-strong/60 hover:text-ink"
                }`}
              >
                <Icon
                  size={16}
                  aria-hidden="true"
                />
                <span
                  aria-hidden="true"
                  className="max-w-full truncate sm:hidden"
                >
                  {tab.short}
                </span>
                <span className="sr-only sm:not-sr-only sm:truncate">
                  {tab.label}
                </span>
              </button>
            );
          })}
        </div>

        <div
          id={`settings-panel-${activeTab}`}
          role="tabpanel"
          aria-labelledby={`settings-tab-${activeTab}`}
          className="pt-2"
        >
          {activeTab === "organization" && (
            <OrganizationSettings
              key={organization.id}
              {...panelProps}
            />
          )}
          {activeTab === "profile" && (
            <ProfileSettings
              key={organization.id}
              {...panelProps}
            />
          )}
          {activeTab === "brand" && (
            <BrandSettings
              key={organization.id}
              {...panelProps}
            />
          )}
          {activeTab === "icp" && (
            <IcpSettings
              key={organization.id}
              {...panelProps}
              selectedIcp={selectedIcp}
              onSelectIcp={(icp) => navigate({ icp: icp ?? null })}
            />
          )}
        </div>
      </>
    );
  }

  return (
    <div className="mx-auto w-full max-w-4xl space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-3xl font-semibold text-ink">Settings</h1>
          <p className="text-ink-secondary">
            Edit everything you set up during onboarding.
          </p>
        </div>
        {organization && list.length > 1 && (
          <div className="w-full space-y-1 sm:w-64">
            <label
              htmlFor="settings-organization"
              className="block text-xs font-medium text-ink-muted"
            >
              Organization
            </label>
            <CustomSelect
              id="settings-organization"
              options={list.map((item) => ({ value: item.id, label: item.name }))}
              value={organization.id}
              onChange={(value) => {
                if (value && value !== organization.id) navigate({ org: value });
              }}
            />
          </div>
        )}
      </header>
      {content}
    </div>
  );
}
