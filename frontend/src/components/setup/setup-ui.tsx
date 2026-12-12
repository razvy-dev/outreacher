import Link from "next/link";
import type { ReactNode } from "react";
import { CheckCircle2 } from "lucide-react";

/** Status card used by the setup pages (success, error and info states). */
export function Notice({
  tone = "default",
  title,
  children,
}: {
  tone?: "default" | "success" | "danger";
  title: string;
  children?: ReactNode;
}) {
  const toneClass = {
    default: "text-ink",
    success: "text-success",
    danger: "text-danger",
  }[tone];
  return (
    <section
      role={tone === "danger" ? "alert" : "status"}
      className="material-glass space-y-4 rounded-2xl border border-border-subtle p-6"
    >
      <h2
        className={`flex items-center gap-2 text-lg font-semibold ${toneClass}`}
      >
        {tone === "success" && (
          <CheckCircle2
            size={20}
            aria-hidden="true"
          />
        )}
        {title}
      </h2>
      {children}
    </section>
  );
}

export function LinkButton({
  href,
  children,
}: {
  href: string;
  children: ReactNode;
}) {
  return (
    <Link
      href={href}
      className="ui-button ui-button-primary"
    >
      {children}
    </Link>
  );
}

/** Titled card grouping the fields of one part of a setup form. */
export function Section({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <section className="material-glass space-y-5 rounded-2xl border border-border-subtle p-5 sm:p-6">
      <header className="space-y-1">
        <h2 className="text-lg font-semibold text-ink">{title}</h2>
        <p className="text-sm text-ink-secondary">{description}</p>
      </header>
      {children}
    </section>
  );
}

export function FieldError({ id, message }: { id: string; message?: string }) {
  if (!message) return null;
  return (
    <p
      id={id}
      role="alert"
      className="text-sm text-danger"
    >
      {message}
    </p>
  );
}
