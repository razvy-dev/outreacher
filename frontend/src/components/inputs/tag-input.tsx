"use client";

import { useId, useState, type KeyboardEvent } from "react";
import { X } from "lucide-react";
import { Input } from "./input";

type TagInputProps = {
  value: string[];
  onChange: (value: string[]) => void;
  id?: string;
  placeholder?: string;
  disabled?: boolean;
  maxTags?: number;
  maxLength?: number;
  "aria-describedby"?: string;
  "aria-invalid"?: boolean;
};

/** Free-text list: Enter or comma adds a tag, Backspace removes the last. */
export function TagInput({
  value,
  onChange,
  id: providedId,
  placeholder = "Type and press Enter",
  disabled = false,
  maxTags = 20,
  maxLength = 120,
  ...ariaProps
}: TagInputProps) {
  const generatedId = useId();
  const id = providedId ?? generatedId;
  const [draft, setDraft] = useState("");
  const isFull = value.length >= maxTags;

  const commitDraft = () => {
    const tag = draft.trim().slice(0, maxLength);
    setDraft("");
    if (!tag || isFull) return;
    const exists = value.some(
      (existing) => existing.toLowerCase() === tag.toLowerCase(),
    );
    if (!exists) onChange([...value, tag]);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter" || event.key === ",") {
      // Enter must never submit the surrounding form from this field.
      event.preventDefault();
      commitDraft();
      return;
    }
    if (event.key === "Backspace" && draft === "" && value.length > 0) {
      onChange(value.slice(0, -1));
    }
  };

  return (
    <div className="min-w-0 space-y-3">
      <Input
        id={id}
        value={draft}
        disabled={disabled || isFull}
        maxLength={maxLength}
        placeholder={isFull ? `Limit of ${maxTags} reached` : placeholder}
        onChange={(event) => setDraft(event.target.value.replace(/,/g, ""))}
        onKeyDown={handleKeyDown}
        onBlur={commitDraft}
        {...ariaProps}
      />
      {value.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {value.map((tag) => (
            <li key={tag}>
              <button
                type="button"
                disabled={disabled}
                aria-label={`Remove ${tag}`}
                onClick={() => onChange(value.filter((item) => item !== tag))}
                className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-border-subtle bg-surface px-3 py-1.5 text-sm text-ink transition-colors hover:border-brand hover:text-brand focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand disabled:opacity-50 motion-reduce:transition-none"
              >
                <span className="truncate">{tag}</span>
                <X
                  size={14}
                  aria-hidden="true"
                />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
