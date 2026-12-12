"use client";

import { useId, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";
import { useOrganizationSetup } from "@/hooks/use-organization-setup";
import { Button } from "@/components/buttons/button";
import { Input } from "./input";
import { PickerPopover } from "./picker-popover";

export type SelectedIndustry = {
  code: string;
  label: string;
};

type IndustryMultiSelectProps = {
  id?: string;
  name?: string;
  value: SelectedIndustry[];
  onChange: (value: SelectedIndustry[]) => void;
  placeholder?: string;
};

export function IndustryMultiSelect({
  id: providedId,
  name,
  value,
  onChange,
  placeholder = "Select industries",
}: IndustryMultiSelectProps) {
  const generatedId = useId();
  const id = providedId ?? generatedId;
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const {
    search,
    setSearch,
    industries,
    hasMore,
    loadMore,
    isPending,
    isError,
    isSuccess,
    isFetching,
  } = useOrganizationSetup({ enabled: open });
  const selectedCodes = new Set(value.map((industry) => industry.code));

  const toggle = (industry: SelectedIndustry) => {
    if (selectedCodes.has(industry.code)) {
      onChange(value.filter((item) => item.code !== industry.code));
      return;
    }
    onChange([...value, { code: industry.code, label: industry.label }]);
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
        value.map((industry) => (
          <input
            key={industry.code}
            type="hidden"
            name={name}
            value={industry.code}
          />
        ))}

      {value.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {value.map((industry) => (
            <li key={industry.code}>
              <button
                type="button"
                className="ui-menu-option"
                aria-label={`Remove ${industry.label}`}
                onClick={() => toggle(industry)}
              >
                {industry.label} ×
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
        label="Industries"
      >
        <div className="ui-menu">
          <div className="p-2">
            <Input
              type="search"
              aria-label="Search industries"
              placeholder="Search industries"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>

          {isPending && (
            <p
              role="status"
              className="p-3 text-sm text-ink-muted"
            >
              Loading industries…
            </p>
          )}

          {isError && (
            <p
              role="alert"
              className="p-3 text-sm"
            >
              Unable to load industries.
            </p>
          )}

          {industries.map((industry) => (
            <button
              key={industry.code}
              type="button"
              className="ui-menu-option"
              aria-pressed={selectedCodes.has(industry.code)}
              onClick={() => toggle(industry)}
            >
              {selectedCodes.has(industry.code) && (
                <Check
                  size={14}
                  aria-hidden="true"
                />
              )}
              {industry.label}
            </button>
          ))}

          {isSuccess && industries.length === 0 && (
            <p className="p-3 text-sm text-ink-muted">No industries found</p>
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
