"use client";

import { Check } from "lucide-react";

export type ChoiceOption<T extends string> = {
  value: T;
  label: string;
};

type ChoiceChipsProps<T extends string> = {
  options: readonly ChoiceOption<T>[];
  value: readonly T[];
  onChange: (value: T[]) => void;
  /** Accessible name of the group; use the visible field label. */
  label: string;
  id?: string;
  disabled?: boolean;
};

/** Multi-select for short, fixed lists: every option is visible at once. */
export function ChoiceChips<T extends string>({
  options,
  value,
  onChange,
  label,
  id,
  disabled = false,
}: ChoiceChipsProps<T>) {
  const toggle = (option: T) => {
    if (value.includes(option)) {
      onChange(value.filter((item) => item !== option));
      return;
    }
    onChange([...value, option]);
  };

  return (
    <div
      id={id}
      role="group"
      aria-label={label}
      className="flex flex-wrap gap-2"
    >
      {options.map((option) => {
        const isSelected = value.includes(option.value);
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={isSelected}
            disabled={disabled}
            onClick={() => toggle(option.value)}
            className={`inline-flex min-h-10 items-center gap-1.5 rounded-full border px-4 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand disabled:cursor-not-allowed disabled:opacity-50 motion-reduce:transition-none ${
              isSelected
                ? "border-brand bg-brand/15 text-brand"
                : "border-border-subtle text-ink-secondary hover:border-brand hover:text-ink"
            }`}
          >
            {isSelected && (
              <Check
                size={14}
                aria-hidden="true"
              />
            )}
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
