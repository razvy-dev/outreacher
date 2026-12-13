"use client";

import { useState, type ReactNode } from "react";
import {
  AlertCircle,
  Ban,
  Check,
  CheckCircle2,
  CircleDashed,
  Copy,
  LoaderCircle,
  PauseCircle,
  XCircle,
} from "lucide-react";
import { shortHash } from "@/components/campaigns/workflow/workflow-utils";

type StatusTone = "neutral" | "brand" | "success" | "danger" | "info";

const STATUS_STYLES: Record<
  string,
  { label: string; tone: StatusTone; Icon: typeof CheckCircle2 }
> = {
  running: { label: "Running", tone: "brand", Icon: LoaderCircle },
  paused: { label: "Paused", tone: "neutral", Icon: PauseCircle },
  succeeded: { label: "Succeeded", tone: "success", Icon: CheckCircle2 },
  failed: { label: "Failed", tone: "danger", Icon: AlertCircle },
  cancelled: { label: "Cancelled", tone: "neutral", Icon: Ban },
  skipped: { label: "Skipped", tone: "neutral", Icon: CircleDashed },
  approved: { label: "Approved", tone: "success", Icon: CheckCircle2 },
  rejected: { label: "Rejected", tone: "danger", Icon: XCircle },
  ready: { label: "Ready", tone: "success", Icon: CheckCircle2 },
  available: { label: "Available", tone: "success", Icon: CheckCircle2 },
  blocked: { label: "Blocked", tone: "danger", Icon: AlertCircle },
  no_change: { label: "No change", tone: "neutral", Icon: CircleDashed },
  review_required: {
    label: "Review required",
    tone: "brand",
    Icon: AlertCircle,
  },
};

const TONE_CLASSES: Record<StatusTone, string> = {
  neutral: "border-border-subtle text-ink-secondary",
  brand: "border-brand/40 text-brand",
  success: "border-success/40 text-success",
  danger: "border-danger/40 text-danger",
  info: "border-info/40 text-info",
};

export function StatusBadge({ status }: { status: string }) {
  const style = STATUS_STYLES[status] ?? {
    label: status,
    tone: "neutral" as const,
    Icon: CircleDashed,
  };
  const Icon = style.Icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-lg border px-2 py-0.5 text-xs font-semibold ${TONE_CLASSES[style.tone]}`}
    >
      <Icon
        size={13}
        aria-hidden="true"
        className={status === "running" ? "animate-spin" : undefined}
      />
      {style.label}
    </span>
  );
}

export function Tag({
  tone = "neutral",
  children,
}: {
  tone?: StatusTone;
  children: ReactNode;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]}`}
    >
      {children}
    </span>
  );
}

/** Short hash with the full value on hover and a copy-to-clipboard button. */
export function HashText({
  value,
  label = "hash",
}: {
  value: string | null | undefined;
  label?: string;
}) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    if (!value) return;
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  }

  if (!value) {
    return <span className="font-mono text-xs text-ink-muted">—</span>;
  }

  return (
    <span className="inline-flex min-w-0 items-center gap-1">
      <code
        title={value}
        className="truncate font-mono text-xs text-ink-secondary"
        data-numeric
      >
        {shortHash(value)}
      </code>
      <button
        type="button"
        onClick={copy}
        aria-label={copied ? `Copied ${label}` : `Copy full ${label}`}
        title={copied ? "Copied" : `Copy full ${label}`}
        className="grid size-6 shrink-0 cursor-pointer place-items-center rounded-md text-ink-muted transition-colors hover:bg-surface-strong/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-brand"
      >
        {copied ? (
          <Check
            size={13}
            aria-hidden="true"
          />
        ) : (
          <Copy
            size={13}
            aria-hidden="true"
          />
        )}
      </button>
    </span>
  );
}

/** Label/value pair for compact metadata grids. */
export function Meta({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="min-w-0">
      <dt className="text-xs font-medium text-ink-muted">{label}</dt>
      <dd className="mt-0.5 min-w-0 text-sm text-ink">{children}</dd>
    </div>
  );
}

export function PanelHeading({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <header className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
      <div className="space-y-1">
        <h3 className="text-lg font-semibold text-ink">{title}</h3>
        {description && (
          <p className="text-sm text-ink-secondary">{description}</p>
        )}
      </div>
      {action}
    </header>
  );
}

export function LoadingLine({ children }: { children: ReactNode }) {
  return (
    <p
      role="status"
      className="inline-flex items-center gap-2 text-sm text-ink-secondary"
    >
      <LoaderCircle
        size={15}
        aria-hidden="true"
        className="animate-spin"
      />
      {children}
    </p>
  );
}

export function EmptyLine({ children }: { children: ReactNode }) {
  return <p className="text-sm text-ink-muted">{children}</p>;
}

export function WarningList({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) return null;
  return (
    <ul className="space-y-1.5">
      {warnings.map((warning) => (
        <li
          key={warning}
          className="flex items-start gap-2 text-sm text-brand"
        >
          <AlertCircle
            size={15}
            aria-hidden="true"
            className="mt-0.5 shrink-0"
          />
          <span className="min-w-0 break-words">{warning}</span>
        </li>
      ))}
    </ul>
  );
}
