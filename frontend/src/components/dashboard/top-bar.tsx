"use client";

import { Search } from "lucide-react";
import { AccountMenu } from "@/components/dashboard/account-menu";

/** Dashboard top bar: large search on the left, account menu on the right. */
export function TopBar() {
  return (
    <header className="material-glass-featured flex items-center gap-4 rounded-2xl border border-border-subtle p-3">
      <form
        role="search"
        className="relative min-w-0 flex-1"
        onSubmit={(event) => event.preventDefault()}
      >
        <Search
          aria-hidden="true"
          size={18}
          className="pointer-events-none absolute top-1/2 left-4 -translate-y-1/2 text-ink-muted"
        />
        <input
          type="search"
          name="q"
          aria-label="Search"
          placeholder="Search…"
          className="ui-input min-h-12 pl-11!"
        />
      </form>
      <AccountMenu />
    </header>
  );
}
