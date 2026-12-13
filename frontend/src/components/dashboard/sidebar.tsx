"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import {
  ChevronDown,
  LayoutDashboard,
  LoaderCircle,
  Megaphone,
  MessageSquareText,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  // UsersRound,
  type LucideIcon,
} from "lucide-react";
import { useCampaignInternationalizationResults } from "@/hooks/use-campaign-internationalization";
import { useCampaigns } from "@/hooks/use-campaigns";
import { useProducts } from "@/hooks/use-products";
import { client } from "@/lib/api/client";
import { countriesLookupCountriesOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { CampaignPublic } from "@/lib/api/generated/types.gen";

const itemClass =
  "flex min-h-11 w-full cursor-pointer items-center gap-3 rounded-xl px-3 text-sm font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-brand";

const idleClass = "text-ink-secondary hover:bg-surface-strong/60 hover:text-ink";
const activeClass = "bg-surface-strong/70 text-ink";

type NavLinkProps = {
  href: string;
  label: string;
  icon: LucideIcon;
  active: boolean;
  expanded: boolean;
};

function NavLink({ href, label, icon: Icon, active, expanded }: NavLinkProps) {
  return (
    <Link
      href={href}
      aria-label={label}
      aria-current={active ? "page" : undefined}
      title={expanded ? undefined : label}
      className={`${itemClass} ${active ? activeClass : idleClass} ${
        expanded ? "" : "justify-center px-0"
      }`}
    >
      <Icon
        aria-hidden="true"
        size={18}
        className={`shrink-0 ${active ? "text-brand" : ""}`}
      />
      {expanded && <span className="truncate">{label}</span>}
    </Link>
  );
}

const subItemClass =
  "flex min-h-9 w-full items-center rounded-lg px-3 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-brand";

type CampaignsMenuProps = {
  pathname: string;
  expanded: boolean;
  onExpandSidebar: () => void;
};

type GeneratedCampaignMenuItemProps = {
  campaign: CampaignPublic;
  href: string;
  active: boolean;
  countryName: (code: string) => string;
};

/** Sidebar dropdown for a generated or generating campaign and its target countries. */
function GeneratedCampaignMenuItem({
  campaign,
  href,
  active,
  countryName,
}: GeneratedCampaignMenuItemProps) {
  const [open, setOpen] = useState(active);
  const results = useCampaignInternationalizationResults(campaign.id);
  const countryResults = results.data?.data ?? [];
  const targetCodes = campaign.target_country_codes ?? [];
  const countryCodes =
    targetCodes.length > 0
      ? targetCodes
      : countryResults.map((item) => item.country_code);
  const isAnyGenerating = countryResults.some(
    (item) => item.status === "pending" || item.status === "running",
  );
  const listId = `sidebar-campaign-${campaign.id}-countries`;

  return (
    <li>
      <div
        className={`flex min-h-9 w-full items-center gap-1 rounded-lg pr-1 text-sm font-medium transition-colors ${
          active ? activeClass : idleClass
        }`}
      >
        <Link
          href={href}
          title={campaign.name}
          aria-current={active ? "page" : undefined}
          className="flex min-h-9 min-w-0 flex-1 items-center gap-2 rounded-lg pl-3 pr-1 focus-visible:outline-2 focus-visible:outline-brand"
        >
          <span className="truncate">{campaign.name}</span>
        </Link>
        {isAnyGenerating && !open && (
          <LoaderCircle
            size={13}
            aria-label="Generating"
            className="shrink-0 animate-spin text-brand"
          />
        )}
        <button
          type="button"
          aria-label={
            open
              ? `Collapse ${campaign.name} countries`
              : `Expand ${campaign.name} countries`
          }
          aria-expanded={open}
          aria-controls={listId}
          onClick={() => setOpen((current) => !current)}
          className="flex size-7 shrink-0 cursor-pointer items-center justify-center rounded-md text-ink-secondary transition-colors hover:bg-surface-strong/70 hover:text-ink focus-visible:outline-2 focus-visible:outline-brand"
        >
          <ChevronDown
            aria-hidden="true"
            size={14}
            className={`transition-transform ${open ? "rotate-180" : ""}`}
          />
        </button>
      </div>
      {open && countryCodes.length > 0 && (
        <ul
          id={listId}
          className="ml-3 flex flex-col gap-0.5 border-l border-border-subtle py-0.5 pl-2.5"
        >
          {countryCodes.map((code) => {
            const result = countryResults.find(
              (item) => item.country_code === code,
            );
            const isGenerating =
              result?.status === "pending" || result?.status === "running";
            const label = countryName(code);
            return (
              <li key={code}>
                <Link
                  href={`${href}?country=${encodeURIComponent(code)}`}
                  title={label}
                  className="flex min-h-8 w-full items-center gap-2 rounded-lg px-2.5 text-xs font-medium text-ink-secondary transition-colors hover:bg-surface-strong/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-brand"
                >
                  {isGenerating ? (
                    <LoaderCircle
                      size={12}
                      aria-label="Generating"
                      className="shrink-0 animate-spin text-brand"
                    />
                  ) : (
                    <span
                      aria-hidden="true"
                      className="size-1.5 shrink-0 rounded-full bg-ink-muted"
                    />
                  )}
                  <span className="min-w-0 flex-1 truncate">{label}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </li>
  );
}

/** "Campaigns" dropdown listing every saved campaign by name. */
function CampaignsMenu({
  pathname,
  expanded,
  onExpandSidebar,
}: CampaignsMenuProps) {
  const inCampaigns = pathname.startsWith("/dashboard/campaigns");
  const [open, setOpen] = useState(inCampaigns);
  const campaigns = useCampaigns();
  const showList = open && expanded;
  const allCountryCodes = [
    ...new Set(
      (campaigns.data ?? []).flatMap(
        (campaign) => campaign.target_country_codes ?? [],
      ),
    ),
  ];
  const countryLabels = useQuery({
    ...countriesLookupCountriesOptions({
      client,
      query: { codes: allCountryCodes },
    }),
    enabled: allCountryCodes.length > 0,
    staleTime: Infinity,
    retry: false,
  });
  const countryName = (code: string) =>
    countryLabels.data?.data.find((item) => item.alpha2_code === code)?.name ??
    code;

  function handleToggle() {
    if (!expanded) {
      // Names do not fit in the collapsed rail: widen it and show the list.
      onExpandSidebar();
      setOpen(true);
      return;
    }
    setOpen((current) => !current);
  }

  return (
    <div className="flex min-h-0 flex-col gap-1">
      <button
        type="button"
        aria-label="Campaigns"
        aria-expanded={showList}
        aria-controls="sidebar-campaigns-list"
        title={expanded ? undefined : "Campaigns"}
        onClick={handleToggle}
        className={`${itemClass} ${inCampaigns ? activeClass : idleClass} ${
          expanded ? "" : "justify-center px-0"
        }`}
      >
        <Megaphone
          aria-hidden="true"
          size={18}
          className={`shrink-0 ${inCampaigns ? "text-brand" : ""}`}
        />
        {expanded && (
          <>
            <span className="flex-1 truncate text-left">Campaigns</span>
            <ChevronDown
              aria-hidden="true"
              size={16}
              className={`shrink-0 transition-transform ${
                showList ? "rotate-180" : ""
              }`}
            />
          </>
        )}
      </button>
      {showList && (
        <ul
          id="sidebar-campaigns-list"
          className="ml-4 flex min-h-0 flex-col gap-0.5 overflow-y-auto border-l border-border-subtle pl-2"
        >
          <li>
            <Link
              href="/dashboard/campaigns/new"
              aria-current={
                pathname === "/dashboard/campaigns/new" ? "page" : undefined
              }
              className={`${subItemClass} ${
                pathname === "/dashboard/campaigns/new"
                  ? activeClass
                  : idleClass
              }`}
            >
              <span className="truncate">+ New campaign</span>
            </Link>
          </li>
          {campaigns.isLoading && (
            <li className="px-3 py-2 text-xs text-ink-secondary">Loading…</li>
          )}
          {campaigns.isError && (
            <li className="px-3 py-2 text-xs text-ink-secondary">
              Couldn&apos;t load campaigns
            </li>
          )}
          {campaigns.data?.length === 0 && (
            <li className="px-3 py-2 text-xs text-ink-secondary">
              No campaigns yet
            </li>
          )}
          {campaigns.data?.map((campaign) => {
            const href = `/dashboard/campaigns/${campaign.id}`;
            const active = pathname === href;
            const hasTargetCountries =
              Boolean(campaign.source_campaign_id) ||
              (campaign.target_country_codes?.length ?? 0) > 0;
            if (hasTargetCountries) {
              return (
                <GeneratedCampaignMenuItem
                  key={campaign.id}
                  campaign={campaign}
                  href={href}
                  active={active}
                  countryName={countryName}
                />
              );
            }
            return (
              <li key={campaign.id}>
                <Link
                  href={href}
                  title={campaign.name}
                  aria-current={active ? "page" : undefined}
                  className={`${subItemClass} ${
                    active ? activeClass : idleClass
                  }`}
                >
                  <span className="truncate">{campaign.name}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

type ProductsMenuProps = {
  pathname: string;
  expanded: boolean;
  onExpandSidebar: () => void;
};

/** "Products" dropdown listing every product of the organization by name. */
function ProductsMenu({
  pathname,
  expanded,
  onExpandSidebar,
}: ProductsMenuProps) {
  const inProducts = pathname.startsWith("/dashboard/product");
  const [open, setOpen] = useState(inProducts);
  const products = useProducts();
  const productList = products.data?.data ?? [];
  const showList = open && expanded;

  function handleToggle() {
    if (!expanded) {
      // Names do not fit in the collapsed rail: widen it and show the list.
      onExpandSidebar();
      setOpen(true);
      return;
    }
    setOpen((current) => !current);
  }

  return (
    <div className="flex min-h-0 flex-col gap-1">
      <button
        type="button"
        aria-label="Products"
        aria-expanded={showList}
        aria-controls="sidebar-products-list"
        title={expanded ? undefined : "Products"}
        onClick={handleToggle}
        className={`${itemClass} ${inProducts ? activeClass : idleClass} ${
          expanded ? "" : "justify-center px-0"
        }`}
      >
        <Package
          aria-hidden="true"
          size={18}
          className={`shrink-0 ${inProducts ? "text-brand" : ""}`}
        />
        {expanded && (
          <>
            <span className="flex-1 truncate text-left">Products</span>
            <ChevronDown
              aria-hidden="true"
              size={16}
              className={`shrink-0 transition-transform ${
                showList ? "rotate-180" : ""
              }`}
            />
          </>
        )}
      </button>
      {showList && (
        <ul
          id="sidebar-products-list"
          className="ml-4 flex min-h-0 flex-col gap-0.5 overflow-y-auto border-l border-border-subtle pl-2"
        >
          <li>
            <Link
              href="/dashboard/product/add"
              aria-current={
                pathname === "/dashboard/product/add" ? "page" : undefined
              }
              className={`${subItemClass} ${
                pathname === "/dashboard/product/add"
                  ? activeClass
                  : idleClass
              }`}
            >
              <span className="truncate">+ New product</span>
            </Link>
          </li>
          {products.isPending && (
            <li className="px-3 py-2 text-xs text-ink-secondary">Loading…</li>
          )}
          {products.isError && (
            <li className="px-3 py-2 text-xs text-ink-secondary">
              Couldn&apos;t load products
            </li>
          )}
          {products.isSuccess && productList.length === 0 && (
            <li className="px-3 py-2 text-xs text-ink-secondary">
              No products yet
            </li>
          )}
          {productList.map((product) => {
            const href = `/dashboard/product/${product.id}`;
            const active = pathname === href;
            return (
              <li key={product.id}>
                <Link
                  href={href}
                  title={product.name}
                  aria-current={active ? "page" : undefined}
                  className={`${subItemClass} ${
                    active ? activeClass : idleClass
                  }`}
                >
                  <span className="truncate">{product.name}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

/** Expandable dashboard navigation rail. */
export function Sidebar() {
  const [expanded, setExpanded] = useState(true);
  const pathname = usePathname();
  const ToggleIcon = expanded ? PanelLeftClose : PanelLeftOpen;
  const inSettings = pathname.startsWith("/dashboard/settings");

  return (
    <aside
      id="dashboard-sidebar"
      aria-label="Dashboard navigation"
      data-expanded={expanded}
      className={`material-glass-featured sticky top-4 hidden h-[calc(100dvh-2rem)] shrink-0 flex-col gap-2 overflow-hidden rounded-2xl border border-border-subtle p-3 transition-[width] duration-300 ease-out motion-reduce:transition-none md:flex ${
        expanded ? "w-64" : "w-[4.5rem]"
      }`}
    >
      <nav
        aria-label="Primary"
        className="flex min-h-0 flex-1 flex-col gap-1"
      >
        <NavLink
          href="/dashboard"
          label="Dashboard"
          icon={LayoutDashboard}
          active={pathname === "/dashboard"}
          expanded={expanded}
        />
        <CampaignsMenu
          pathname={pathname}
          expanded={expanded}
          onExpandSidebar={() => setExpanded(true)}
        />
        <ProductsMenu
          pathname={pathname}
          expanded={expanded}
          onExpandSidebar={() => setExpanded(true)}
        />
        {/* <NavLink
          href="/dashboard/creators"
          label="Influencers"
          icon={UsersRound}
          active={pathname.startsWith("/dashboard/creators")}
          expanded={expanded}
        /> */}
        <NavLink
          href="/dashboard/chat"
          label="Chat"
          icon={MessageSquareText}
          active={pathname.startsWith("/dashboard/chat")}
          expanded={expanded}
        />
      </nav>
      <NavLink
        href="/dashboard/settings"
        label="Settings"
        icon={Settings}
        active={inSettings}
        expanded={expanded}
      />
      <button
        type="button"
        aria-label={expanded ? "Collapse sidebar" : "Expand sidebar"}
        aria-expanded={expanded}
        aria-controls="dashboard-sidebar"
        onClick={() => setExpanded((current) => !current)}
        className={`${itemClass} ${idleClass} ${expanded ? "" : "justify-center px-0"}`}
      >
        <ToggleIcon
          aria-hidden="true"
          size={18}
          className="shrink-0"
        />
        {expanded && <span className="truncate">Collapse</span>}
      </button>
    </aside>
  );
}
