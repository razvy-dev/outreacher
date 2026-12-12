"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { AlertCircle, CheckCircle2, Info } from "lucide-react";
import { Button } from "@/components/buttons/button";

/** Shows a confirmation for a few seconds after a successful save. */
export function useSavedFlash(durationMs = 4000) {
  const [message, setMessage] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clear = useCallback(() => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    setMessage(null);
  }, []);

  const flash = useCallback(
    (text: string) => {
      if (timer.current) clearTimeout(timer.current);
      setMessage(text);
      timer.current = setTimeout(() => setMessage(null), durationMs);
    },
    [durationMs],
  );

  useEffect(() => clear, [clear]);

  return { message, flash, clear };
}

export function StatusBanner({
  tone,
  children,
}: {
  tone: "success" | "info" | "danger";
  children: ReactNode;
}) {
  const Icon = { success: CheckCircle2, info: Info, danger: AlertCircle }[tone];
  const toneClass = {
    success: "text-success",
    info: "text-info",
    danger: "text-danger",
  }[tone];
  return (
    <div
      role={tone === "danger" ? "alert" : "status"}
      className="material-glass flex items-start gap-3 rounded-2xl border border-border-subtle px-4 py-3 text-sm text-ink-secondary"
    >
      <Icon
        size={18}
        aria-hidden="true"
        className={`mt-0.5 shrink-0 ${toneClass}`}
      />
      <div className="min-w-0 space-y-1">{children}</div>
    </div>
  );
}

/** Placeholder shown while a settings tab loads its data. */
export function SettingsSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div
      role="status"
      aria-label="Loading"
      className="space-y-4"
    >
      {Array.from({ length: rows }, (_, index) => (
        <div
          key={index}
          className="material-glass h-32 animate-pulse rounded-2xl border border-border-subtle motion-reduce:animate-none"
        />
      ))}
      <span className="sr-only">Loading…</span>
    </div>
  );
}

export function LoadError({
  what,
  onRetry,
}: {
  what: string;
  onRetry: () => void;
}) {
  return (
    <StatusBanner tone="danger">
      <p className="font-semibold text-ink">Couldn&apos;t load {what}.</p>
      <p>Check your connection and try again.</p>
      <div className="pt-2">
        <Button
          variant="secondary"
          onClick={onRetry}
        >
          Try again
        </Button>
      </div>
    </StatusBanner>
  );
}

/** Heading block at the top of each settings tab. */
export function PanelHeader({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0 space-y-1">
        <h2 className="text-xl font-semibold text-ink">{title}</h2>
        <p className="text-sm text-ink-secondary">{description}</p>
      </div>
      {action}
    </header>
  );
}
