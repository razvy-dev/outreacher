"use client";

import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type ComponentProps,
} from "react";
import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import { PickerPopover } from "./picker-popover";
import { Field } from "./field";
import { Input } from "./input";
import { TimePicker } from "./time-picker";

export type CalendarInputProps = Omit<ComponentProps<"input">, "type"> & {
  type: "date" | "time" | "datetime-local" | "month";
  label?: string;
};
const pad = (value: number) => String(value).padStart(2, "0");

/** Native input contract: works with register(), Controller, and plain forms. */
export function CalendarInput({
  label,
  type,
  id: providedId,
  value,
  defaultValue,
  onChange,
  ref,
  ...props
}: CalendarInputProps) {
  const generatedId = useId();
  const id = providedId ?? generatedId;
  const initialValue = useMemo(
    () =>
      String(
        defaultValue ??
          (type === "time"
            ? "09:30"
            : type === "month"
              ? `${new Date().getFullYear()}-${pad(new Date().getMonth() + 1)}`
              : ""),
      ),
    [defaultValue, type],
  );
  const [internal, setInternal] = useState(initialValue);
  const selected = String(value ?? internal);
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<Date | null>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const input = useRef<HTMLInputElement | null>(null);
  useEffect(() => {
    const form = input.current?.form;
    const reset = () => {
      if (value === undefined) setInternal(initialValue);
    };
    form?.addEventListener("reset", reset);
    return () => form?.removeEventListener("reset", reset);
  }, [defaultValue, initialValue, value]);

  const commit = (next: string, close = true) => {
    const element = input.current;
    if (!element) return;
    // Use the native setter so React and form libraries receive a real change event.
    Object.getOwnPropertyDescriptor(
      HTMLInputElement.prototype,
      "value",
    )?.set?.call(element, next);
    if (value === undefined) setInternal(next);
    element.dispatchEvent(new Event("input", { bubbles: true }));
    if (close) {
      setOpen(false);
      trigger.current?.focus();
    }
  };
  const isCalendar = type === "date" || type === "datetime-local";
  const isCustomPicker = type === "time" || type === "month";
  const displayValue =
    type === "month" && selected
      ? new Date(`${selected}-01T12:00:00`).toLocaleDateString("en-US", {
          month: "long",
          year: "numeric",
        })
      : selected;
  const content = (
    <div className="relative min-w-0">
      <Input
        {...props}
        ref={(element) => {
          input.current = element;
          if (typeof ref === "function") return ref(element);
          if (ref) ref.current = element;
        }}
        id={id}
        type={isCustomPicker ? "text" : type}
        value={isCustomPicker ? displayValue : value}
        defaultValue={defaultValue}
        readOnly={isCustomPicker || props.readOnly}
        onChange={(event) => {
          if (value === undefined) setInternal(event.target.value);
          onChange?.(event);
        }}
        className={`${isCalendar || isCustomPicker ? "pr-12 " : ""}${props.className ?? ""}`}
      />
      {(isCalendar || isCustomPicker) && (
        <>
          <button
            ref={trigger}
            type="button"
            className="absolute inset-y-0 right-1 px-2 text-ink-secondary"
            disabled={props.disabled || props.readOnly}
            aria-label={`Choose ${label ?? type}`}
            aria-haspopup="dialog"
            aria-expanded={open}
            aria-controls={`${id}-picker`}
            onClick={() => {
              const current = selected;
              if (value === undefined) setInternal(current);
              const date = current
                ? new Date(`${current.slice(0, 10)}T12:00:00`)
                : new Date();
              setView(Number.isNaN(date.getTime()) ? new Date() : date);
              setOpen(!open);
            }}
          >
            {isCalendar ? <CalendarDays size={18} aria-hidden="true" /> : "⌄"}
          </button>
          <PickerPopover
            id={`${id}-picker`}
            open={open}
            onOpenChange={setOpen}
            anchor={trigger}
            label={label ?? "Choose date"}
          >
            {isCustomPicker && type === "time" && (
              <div className="ui-time-picker">
                <TimePicker
                  value={selected || "09:30"}
                  disabled={props.disabled}
                  onChange={(next) => commit(next)}
                />
                <button
                  type="button"
                  className="ui-picker-confirm"
                  onClick={() => {
                    setOpen(false);
                    trigger.current?.focus();
                  }}
                >
                  Apply time
                </button>
              </div>
            )}
            {isCustomPicker && type === "month" && (
              <div className="ui-calendar">
                <strong>Choose a month</strong>
                <div className="ui-time-grid">
                  {Array.from({ length: 12 }, (_, index) => {
                    const month = `${(view ?? new Date()).getFullYear()}-${pad(index + 1)}`;
                    return (
                      <button
                        type="button"
                        key={month}
                        className={selected === month ? "is-selected" : ""}
                        onClick={() => commit(month)}
                      >
                        {new Date(`${month}-01T12:00:00`).toLocaleDateString(
                          "en-US",
                          { month: "long" },
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
            {isCalendar && view && (
              <div
                className={
                  type === "datetime-local"
                    ? "ui-calendar is-datetime"
                    : "ui-calendar"
                }
              >
                <div>
                  <div className="flex items-center justify-between">
                    <button
                      type="button"
                      className="ui-calendar-nav"
                      aria-label="Previous month"
                      onClick={() =>
                        setView(
                          new Date(view.getFullYear(), view.getMonth() - 1, 1),
                        )
                      }
                    >
                      <ChevronLeft size={18} />
                    </button>
                    <strong aria-live="polite">
                      {view.toLocaleDateString("en-US", {
                        month: "long",
                        year: "numeric",
                      })}
                    </strong>
                    <button
                      type="button"
                      className="ui-calendar-nav"
                      aria-label="Next month"
                      onClick={() =>
                        setView(
                          new Date(view.getFullYear(), view.getMonth() + 1, 1),
                        )
                      }
                    >
                      <ChevronRight size={18} />
                    </button>
                  </div>
                  <div className="ui-calendar-weekdays" aria-hidden="true">
                    {["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"].map((day) => (
                      <span key={day}>{day}</span>
                    ))}
                  </div>
                  <div className="ui-calendar-grid">
                    {Array.from(
                      {
                        length: new Date(
                          view.getFullYear(),
                          view.getMonth(),
                          1,
                        ).getDay(),
                      },
                      (_, index) => (
                        <span key={`empty-${index}`} />
                      ),
                    )}
                    {Array.from(
                      {
                        length: new Date(
                          view.getFullYear(),
                          view.getMonth() + 1,
                          0,
                        ).getDate(),
                      },
                      (_, index) => {
                        const date = `${view.getFullYear()}-${pad(view.getMonth() + 1)}-${pad(index + 1)}`;
                        const next =
                          type === "datetime-local"
                            ? `${date}T${selected.split("T")[1] || "00:00"}`
                            : date;
                        return (
                          <button
                            key={date}
                            type="button"
                            aria-label={date}
                            aria-pressed={selected.slice(0, 10) === date}
                            className={
                              selected.slice(0, 10) === date
                                ? "is-selected"
                                : ""
                            }
                            disabled={Boolean(
                              (props.min &&
                                date < String(props.min).slice(0, 10)) ||
                              (props.max &&
                                date > String(props.max).slice(0, 10)),
                            )}
                            onClick={() =>
                              commit(next, type !== "datetime-local")
                            }
                          >
                            {index + 1}
                          </button>
                        );
                      },
                    )}
                  </div>
                </div>
                {type === "datetime-local" && (
                  <div className="ui-picker-time">
                    <TimePicker
                      value={selected.split("T")[1] || "09:30"}
                      disabled={props.disabled}
                      onChange={(next) =>
                        commit(
                          `${selected.slice(0, 10) || new Date().toISOString().slice(0, 10)}T${next}`,
                          false,
                        )
                      }
                    />
                    <button
                      type="button"
                      className="ui-picker-confirm"
                      onClick={() => {
                        setOpen(false);
                        trigger.current?.focus();
                      }}
                    >
                      Apply date and time
                    </button>
                  </div>
                )}
              </div>
            )}
          </PickerPopover>
        </>
      )}
    </div>
  );
  return label ? (
    <Field label={label} htmlFor={id}>
      {content}
    </Field>
  ) : (
    content
  );
}
