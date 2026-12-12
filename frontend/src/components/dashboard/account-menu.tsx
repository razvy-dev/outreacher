"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ChevronDown, LogOut, Settings } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { PickerPopover } from "@/components/inputs/picker-popover";
import { useCurrentUser, useLogout } from "@/hooks/use-auth";

/** Account details with a dropdown holding settings and log out. */
export function AccountMenu() {
  const { user } = useCurrentUser();
  const logout = useLogout();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const displayName = user?.full_name || user?.email || "Account";
  const initial = displayName.charAt(0).toUpperCase();

  const onLogout = async () => {
    try {
      await logout.mutateAsync({});
      router.replace("/login");
    } catch {
      // The mutation state renders the error without losing the session.
    }
  };

  return (
    <>
      <button
        ref={trigger}
        type="button"
        aria-label="Account menu"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls="account-menu"
        onClick={() => setOpen((current) => !current)}
        className="flex min-h-12 cursor-pointer items-center gap-3 rounded-xl px-3 transition-colors hover:bg-surface-strong focus-visible:outline-2 focus-visible:outline-brand"
      >
        <span
          aria-hidden="true"
          className="grid size-8 place-items-center rounded-full bg-brand text-sm font-bold text-brand-foreground"
        >
          {initial}
        </span>
        <span className="hidden max-w-48 truncate text-sm font-semibold sm:block">
          {displayName}
        </span>
        <ChevronDown aria-hidden="true" size={16} className="text-ink-muted" />
      </button>
      <PickerPopover
        id="account-menu"
        label="Account"
        open={open}
        onOpenChange={setOpen}
        anchor={trigger}
      >
        <div className="flex w-72 flex-col gap-4 p-4">
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold">{displayName}</p>
            {user?.full_name && (
              <p className="truncate text-sm text-ink-muted">{user.email}</p>
            )}
          </div>
          <Link
            href="/dashboard/settings"
            onClick={() => setOpen(false)}
            className="ui-button ui-button-ghost justify-start"
          >
            <Settings
              aria-hidden="true"
              size={16}
            />
            Settings
          </Link>
          <Button
            variant="secondary"
            onClick={() => void onLogout()}
            disabled={logout.isPending}
          >
            <LogOut aria-hidden="true" size={16} />
            {logout.isPending ? "Signing out…" : "Log out"}
          </Button>
          {logout.isError && (
            <p role="alert" className="text-sm text-danger">
              Unable to sign out. Please try again.
            </p>
          )}
        </div>
      </PickerPopover>
    </>
  );
}
