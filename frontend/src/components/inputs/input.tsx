import type { ComponentProps } from "react";

/** Native semantics with the Outreacher control treatment. */
export function Input({
  className = "",
  type = "text",
  ...props
}: ComponentProps<"input">) {
  return <input type={type} className={`ui-input ${className}`} {...props} />;
}

export function Textarea({
  className = "",
  ...props
}: ComponentProps<"textarea">) {
  return <textarea className={`ui-input ${className}`} {...props} />;
}

export function Select({ className = "", ...props }: ComponentProps<"select">) {
  return <select className={`ui-input ${className}`} {...props} />;
}
