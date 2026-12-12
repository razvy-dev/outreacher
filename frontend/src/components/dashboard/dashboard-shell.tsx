import type { ReactNode } from "react";
import { Sidebar } from "@/components/dashboard/sidebar";
import { TopBar } from "@/components/dashboard/top-bar";

/** Dashboard frame: sidebar on the left, top bar and page content on the right. */
export function DashboardShell({ children }: { children: ReactNode }) {
  return (
    <div className="material-canvas relative min-h-dvh overflow-hidden">
      <div
        aria-hidden="true"
        className="material-atmosphere pointer-events-none absolute inset-x-0 top-0 h-[120rem]"
      />
      <div
        aria-hidden="true"
        className="material-refraction-field pointer-events-none absolute inset-0"
      />
      <div className="relative flex min-h-dvh items-start gap-4 p-4">
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <TopBar />
          <main className="flex-1 p-2 sm:p-4">{children}</main>
        </div>
      </div>
    </div>
  );
}
