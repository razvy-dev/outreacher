"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import {
  LayoutDashboard,
  Megaphone,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  UsersRound,
  type LucideIcon,
} from "lucide-react";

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
        className="flex flex-1 flex-col gap-1"
      >
        <NavLink
          href="/dashboard"
          label="Dashboard"
          icon={LayoutDashboard}
          active={pathname === "/dashboard"}
          expanded={expanded}
        />
        <NavLink
          href="/dashboard/campaigns/new"
          label="New campaign"
          icon={Megaphone}
          active={pathname.startsWith("/dashboard/campaigns")}
          expanded={expanded}
        />
        <NavLink
          href="/dashboard/creators"
          label="Influencers"
          icon={UsersRound}
          active={pathname.startsWith("/dashboard/creators")}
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
