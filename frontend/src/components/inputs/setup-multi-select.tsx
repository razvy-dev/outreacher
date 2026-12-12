"use client";

import { useId, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";
import {
  useOrganizationSetup,
  type SetupOption,
  type SetupResource,
} from "@/hooks/use-organization-setup";
import { Button } from "@/components/buttons/button";
import { Input } from "./input";
import { PickerPopover } from "./picker-popover";

export type SelectedOption = SetupOption;

type SetupMultiSelectProps = {
  resource: SetupResource;
  /** Plural noun used in labels and status messages, e.g. "countries". */
  noun: string;
  id?: string;
  name?: string;
  value: SelectedOption[];
  onChange: (value: SelectedOption[]) => void;
  placeholder?: string;
};

export function SetupMultiSelect({
  resource,
  noun,
  id: providedId,
  name,
  value,
  onChange,
  placeholder = `Select ${noun}`,
}: SetupMultiSelectProps) {
  const generatedId = useId();
  const id = providedId ?? generatedId;
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const {
    search,
    setSearch,
    options,
    hasMore,
    loadMore,
    isPending,
    isError,
    isSuccess,
    isFetching,
  } = useOrganizationSetup({ enabled: open, resource });
  const selectedCodes = new Set(value.map((item) => item.code));

  const toggle = (option: SelectedOption) => {
    if (selectedCodes.has(option.code)) {
      onChange(value.filter((item) => item.code !== option.code));
      return;
    }
    onChange([...value, { code: option.code, label: option.label }]);
  };

  return (
    <div className="relative min-w-0 space-y-3">
      <button
        ref={trigger}
        id={id}
        type="button"
        className="ui-input ui-trigger"
        role="combobox"
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-controls={`${id}-options`}
        onClick={() => setOpen(!open)}
      >
        <span className="truncate">
          {value.length > 0
            ? `${value.length} selected`
            : placeholder}
        </span>
        <ChevronDown
          size={16}
          aria-hidden="true"
        />
      </button>

      {name &&
        value.map((item) => (
          <input
            key={item.code}
            type="hidden"
            name={name}
            value={item.code}
          />
        ))}

      {value.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {value.map((item) => (
            <li key={item.code}>
              <button
                type="button"
                className="ui-menu-option"
                aria-label={`Remove ${item.label}`}
                onClick={() => toggle(item)}
              >
                {item.label} ×
              </button>
            </li>
          ))}
        </ul>
      )}

      <PickerPopover
        id={`${id}-options`}
        open={open}
        onOpenChange={setOpen}
        anchor={trigger}
        label={noun.charAt(0).toUpperCase() + noun.slice(1)}
      >
        <div className="ui-menu">
          <div className="p-2">
            <Input
              type="search"
              aria-label={`Search ${noun}`}
              placeholder={`Search ${noun}`}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>

          {isPending && (
            <p
              role="status"
              className="p-3 text-sm text-ink-muted"
            >
              Loading {noun}…
            </p>
          )}

          {isError && (
            <p
              role="alert"
              className="p-3 text-sm"
            >
              Unable to load {noun}.
            </p>
          )}

          {options.map((option) => (
            <button
              key={option.code}
              type="button"
              className="ui-menu-option"
              aria-pressed={selectedCodes.has(option.code)}
              onClick={() => toggle(option)}
            >
              {selectedCodes.has(option.code) && (
                <Check
                  size={14}
                  aria-hidden="true"
                />
              )}
              {option.label}
            </button>
          ))}

          {isSuccess && options.length === 0 && (
            <p className="p-3 text-sm text-ink-muted">No {noun} found</p>
          )}

          {hasMore && (
            <div className="p-2">
              <Button
                variant="ghost"
                disabled={isFetching}
                onClick={() => loadMore()}
              >
                {isFetching ? "Loading…" : "Show more"}
              </Button>
            </div>
          )}
        </div>
      </PickerPopover>
    </div>
  );
}
