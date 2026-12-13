"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Check, Copy } from "lucide-react";

/** Copies text to the clipboard. Never sends or opens anything. */
export function CopyButton({
  value,
  label,
  children,
}: {
  value: string;
  label: string;
  children?: ReactNode;
}) {
  const [copied, setCopied] = useState(false);
  const timer = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timer.current !== null) window.clearTimeout(timer.current);
    };
  }, []);

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      if (timer.current !== null) window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  }

  const Icon = copied ? Check : Copy;

  return (
    <button
      type="button"
      onClick={() => void copy()}
      aria-label={copied ? `Copied: ${label}` : label}
      title={copied ? "Copied" : label}
      className="inline-flex min-h-8 cursor-pointer items-center gap-1.5 rounded-md px-1.5 text-xs font-medium text-ink-secondary transition-colors hover:bg-surface-strong/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-brand"
    >
      <Icon
        size={14}
        aria-hidden="true"
      />
      {children}
    </button>
  );
}
