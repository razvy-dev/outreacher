"use client";

import type { ReactNode } from "react";
import { usePathname } from "next/navigation";
import { Sidebar } from "@/components/dashboard/sidebar";
import { TopBar } from "@/components/dashboard/top-bar";

/** Dashboard frame: sidebar on the left, top bar and page content on the right. */
export function DashboardShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  // The chat workspace owns its scrolling regions, so it needs a bounded
  // viewport instead of a page that grows with content.
  const boundedViewport = pathname.startsWith("/dashboard/chat");

  return (
    <div className="material-canvas relative min-h-dvh overflow-clip">
      <div
        aria-hidden="true"
        className="material-atmosphere pointer-events-none absolute inset-x-0 top-0 h-[120rem]"
      />
      <div
        aria-hidden="true"
        className="material-refraction-field pointer-events-none absolute inset-0"
      />
      <div
        className={`relative flex gap-4 p-4 ${
          boundedViewport ? "h-dvh" : "min-h-dvh"
        }`}
      >
        <Sidebar />
        <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-4">
          <TopBar />
          <main className="flex min-h-0 flex-1 flex-col p-2 sm:p-4">
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}
