"use client";

import { useEffect, useId, useRef, useState, type ComponentProps } from "react";
import { Check, ChevronDown } from "lucide-react";
import { PickerPopover } from "./picker-popover";

export type SelectOption =
  string | { value: string; label: string; disabled?: boolean };
type BaseProps = Omit<
  ComponentProps<"select">,
  | "value"
  | "defaultValue"
  | "onChange"
  | "multiple"
  | "children"
  | "ref"
  | "onBlur"
> & {
  ref?: ComponentProps<"button">["ref"];
  onBlur?: ComponentProps<"button">["onBlur"];
  options: readonly SelectOption[];
  placeholder?: string;
};
export type CustomSelectProps = BaseProps &
  (
    | {
        multiple?: false;
        value?: string;
        defaultValue?: string;
        onChange?: (value: string) => void;
      }
    | {
        multiple: true;
        value?: string[];
        defaultValue?: string[];
        onChange?: (value: string[]) => void;
      }
  );

export function CustomSelect(props: CustomSelectProps) {
  const {
    options,
    placeholder = "Choose an option",
    multiple,
    value,
    defaultValue,
    onChange,
    id: providedId,
    className = "",
    disabled,
    ref,
    onBlur,
    ...selectProps
  } = props;
  const generatedId = useId();
  const id = providedId ?? generatedId;
  const [internal, setInternal] = useState<string | string[]>(
    defaultValue ?? (multiple ? [] : ""),
  );
  const selected = value ?? internal;
  const values = Array.isArray(selected)
    ? selected
    : selected
      ? [selected]
      : [];
  const normalized = options.map((option) =>
    typeof option === "string" ? { value: option, label: option } : option,
  );
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const native = useRef<HTMLSelectElement | null>(null);
  useEffect(() => {
    const form = native.current?.form;
    const reset = () => {
      if (value === undefined)
        setInternal(defaultValue ?? (multiple ? [] : ""));
    };
    form?.addEventListener("reset", reset);
    return () => form?.removeEventListener("reset", reset);
  }, [value, defaultValue, multiple]);
  const commit = (next: string | string[]) => {
    if (value === undefined) setInternal(next);
    if (multiple)
      (onChange as ((value: string[]) => void) | undefined)?.(next as string[]);
    else (onChange as ((value: string) => void) | undefined)?.(next as string);
  };

  return (
    <div className="relative min-w-0">
      <select
        {...selectProps}
        ref={(element) => {
          native.current = element;
        }}
        id={`${id}-native`}
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        disabled={disabled}
        multiple={multiple}
        value={selected}
        onChange={(event) =>
          commit(
            multiple
              ? Array.from(
                  event.target.selectedOptions,
                  (option) => option.value,
                )
              : event.target.value,
          )
        }
        onInvalid={(event) => {
          event.preventDefault();
          trigger.current?.focus();
          selectProps.onInvalid?.(event);
        }}
      >
        {!multiple && <option value="">{placeholder}</option>}
        {normalized.map((option) => (
          <option
            key={option.value}
            value={option.value}
            disabled={option.disabled}
          >
            {option.label}
          </option>
        ))}
      </select>
      <button
        ref={(element) => {
          trigger.current = element;
          if (typeof ref === "function") return ref(element);
          if (ref) ref.current = element;
        }}
        id={id}
        type="button"
        className={`ui-input ui-trigger ${className}`}
        disabled={disabled}
        aria-label={selectProps["aria-label"]}
        aria-labelledby={selectProps["aria-labelledby"]}
        aria-describedby={selectProps["aria-describedby"]}
        aria-invalid={selectProps["aria-invalid"]}
        aria-required={selectProps.required}
        role="combobox"
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-controls={`${id}-options`}
        onBlur={onBlur}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            setOpen(true);
          }
        }}
        onClick={() => setOpen(!open)}
      >
        <span className="truncate">
          {normalized
            .filter((option) => values.includes(option.value))
            .map((option) => option.label)
            .join(", ") || placeholder}
        </span>
        <ChevronDown size={16} aria-hidden="true" />
      </button>
      <PickerPopover
        id={`${id}-options`}
        open={open}
        onOpenChange={setOpen}
        anchor={trigger}
        label={selectProps["aria-label"] ?? placeholder}
      >
        <div
          className="ui-menu"
          onKeyDown={(event) => {
            if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key))
              return;
            event.preventDefault();
            const buttons = Array.from(
              event.currentTarget.querySelectorAll<HTMLButtonElement>(
                "button:not(:disabled)",
              ),
            );
            const index = buttons.indexOf(
              document.activeElement as HTMLButtonElement,
            );
            const next =
              event.key === "Home"
                ? 0
                : event.key === "End"
                  ? buttons.length - 1
                  : (index +
                      (event.key === "ArrowDown" ? 1 : -1) +
                      buttons.length) %
                    buttons.length;
            buttons[next]?.focus();
          }}
        >
          {normalized.map((option) => (
            <button
              key={option.value}
              type="button"
              className="ui-menu-option"
              disabled={option.disabled}
              aria-pressed={values.includes(option.value)}
              onClick={() => {
                commit(
                  multiple
                    ? values.includes(option.value)
                      ? values.filter((item) => item !== option.value)
                      : [...values, option.value]
                    : option.value,
                );
                if (!multiple) {
                  setOpen(false);
                  trigger.current?.focus();
                }
              }}
            >
              {values.includes(option.value) && (
                <Check size={14} aria-hidden="true" />
              )}
              {option.label}
            </button>
          ))}
          {normalized.length === 0 && (
            <p className="p-3 text-sm text-ink-muted">No options available</p>
          )}
        </div>
      </PickerPopover>
    </div>
  );
}
