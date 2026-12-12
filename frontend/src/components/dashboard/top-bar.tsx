"use client";

import { AccountMenu } from "@/components/dashboard/account-menu";
import { SearchBox } from "@/components/dashboard/search-box";

/** Dashboard top bar: large search on the left, account menu on the right. */
export function TopBar() {
  return (
    <header className="material-glass-featured flex items-center gap-4 rounded-2xl border border-border-subtle p-3">
      <SearchBox />
      <AccountMenu />
    </header>
  );
}
