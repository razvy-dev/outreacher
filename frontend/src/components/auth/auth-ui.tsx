"use client";

import Link from "next/link";
import { Eye, EyeOff } from "lucide-react";
import { useState, type ComponentProps, type ReactNode } from "react";
import { Input } from "@/components/inputs/input";
import { Field } from "@/components/inputs/field";

export function AuthHeading({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <header className="mb-8">
      <h1 className="text-3xl font-bold tracking-[-0.035em] text-ink sm:text-4xl">
        {title}
      </h1>
      <p className="mt-3 text-sm leading-6 text-ink-secondary">{children}</p>
    </header>
  );
}

export function AuthField({
  label,
  error,
  hint,
  className = "",
  ...props
}: ComponentProps<"input"> & {
  id: string;
  label: string;
  error?: string;
  hint?: string;
}) {
  const [visible, setVisible] = useState(false);
  const password = props.type === "password";
  const descriptionId = `${props.id}-description`;
  return (
    <Field label={label} htmlFor={props.id}>
      <div className="relative">
        <Input
          {...props}
          type={password && visible ? "text" : props.type}
          className={`${password ? "pr-18 " : ""}text-base sm:text-sm ${className}`}
          aria-invalid={Boolean(error)}
          aria-describedby={error || hint ? descriptionId : undefined}
        />
        {password && (
          <button
            type="button"
            className="absolute inset-y-0 right-1 grid min-w-11 place-items-center text-ink-secondary transition-colors hover:text-brand focus-visible:rounded focus-visible:outline-2 focus-visible:outline-brand focus-visible:outline-offset-4 motion-reduce:transition-none"
            aria-label={`${visible ? "Hide" : "Show"} ${label.toLowerCase()}`}
            aria-pressed={visible}
            onClick={() => setVisible((value) => !value)}
          >
            {visible ? (
              <EyeOff size={18} strokeWidth={1.8} aria-hidden="true" />
            ) : (
              <Eye size={18} strokeWidth={1.8} aria-hidden="true" />
            )}
          </button>
        )}
      </div>
      {(error || hint) && (
        <p
          id={descriptionId}
          className={`text-xs leading-5 ${error ? "text-danger" : "text-ink-muted"}`}
        >
          {error || hint}
        </p>
      )}
    </Field>
  );
}

export function AuthError({ message }: { message?: string }) {
  return message ? (
    <p
      role="alert"
      className="rounded-xl border border-danger/40 bg-danger/10 p-3 text-sm leading-6 text-ink"
    >
      {message}
    </p>
  ) : null;
}

export function AuthLink({
  children,
  href,
}: {
  children: ReactNode;
  href: string;
}) {
  return (
    <Link
      className="font-semibold text-brand underline decoration-transparent underline-offset-4 transition-[text-decoration-color] hover:decoration-current focus-visible:rounded focus-visible:outline-2 focus-visible:outline-brand focus-visible:outline-offset-4 motion-reduce:transition-none"
      href={href}
    >
      {children}
    </Link>
  );
}

export function AuthSuccess({
  title,
  children,
  href = "/login",
  action = "Back to sign in",
}: {
  title: string;
  children: ReactNode;
  href?: string;
  action?: string;
}) {
  return (
    <div role="status">
      <svg
        className="mb-6 size-10 text-success"
        viewBox="0 0 32 32"
        fill="none"
        aria-hidden="true"
      >
        <circle
          cx="16"
          cy="16"
          r="14"
          stroke="currentColor"
          strokeWidth="1.5"
        />
        <path
          d="m10 16 4 4 8-8"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <AuthHeading title={title}>{children}</AuthHeading>
      <AuthLink href={href}>{action}</AuthLink>
    </div>
  );
}
