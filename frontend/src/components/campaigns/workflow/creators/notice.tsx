import type { ReactNode } from "react";
import { AlertCircle, Info, TriangleAlert } from "lucide-react";

type NoticeTone = "info" | "warning" | "danger";

const TONE_CLASSES: Record<NoticeTone, string> = {
  info: "border-info/40 text-ink",
  warning: "border-brand/40 text-ink",
  danger: "border-danger/40 text-ink",
};

const ICON_CLASSES: Record<NoticeTone, string> = {
  info: "text-info",
  warning: "text-brand",
  danger: "text-danger",
};

const ICONS = {
  info: Info,
  warning: TriangleAlert,
  danger: AlertCircle,
};

/**
 * Full-border notice with an icon and a text title, so meaning never rests on
 * color alone. `role` is `status` for passive results and `alert` for errors.
 */
export function Notice({
  tone,
  title,
  role = "status",
  children,
}: {
  tone: NoticeTone;
  title: string;
  role?: "status" | "alert";
  children?: ReactNode;
}) {
  const Icon = ICONS[tone];
  return (
    <div
      role={role}
      className={`flex items-start gap-3 rounded-xl border px-4 py-3 ${TONE_CLASSES[tone]}`}
    >
      <Icon
        size={18}
        aria-hidden="true"
        className={`mt-0.5 shrink-0 ${ICON_CLASSES[tone]}`}
      />
      <div className="min-w-0 space-y-1 text-sm">
        <p className="font-semibold">{title}</p>
        {children && (
          <div className="space-y-1 break-words text-ink-secondary">
            {children}
          </div>
        )}
      </div>
    </div>
  );
}

/** Step heading: a number the text names, so order is not conveyed by style. */
export function StepHeading({
  step,
  title,
  id,
}: {
  step: number;
  title: string;
  id: string;
}) {
  return (
    <h4
      id={id}
      className="flex items-center gap-2 text-base font-semibold text-ink"
    >
      <span
        className="font-mono text-sm text-ink-muted"
        data-numeric
      >
        {step}.
      </span>
      {title}
    </h4>
  );
}
