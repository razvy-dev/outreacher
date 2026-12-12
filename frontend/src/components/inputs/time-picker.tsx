"use client";

import { useId, useState } from "react";

type TimePickerProps = {
  value?: string;
  defaultValue?: string;
  disabled?: boolean;
  onChange?: (value: string) => void;
};

const pad = (value: number) => String(value).padStart(2, "0");

function parseTime(value: string) {
  const [rawHour = "09", rawMinute = "30"] = value.split(":");
  const hour24 = Number(rawHour);
  return {
    hour: hour24 % 12 || 12,
    minute: Math.min(59, Number(rawMinute) || 0),
    meridiem: hour24 >= 12 ? "PM" : "AM",
  } as const;
}

export function TimePicker({
  value,
  defaultValue = "00:00",
  disabled = false,
  onChange,
}: TimePickerProps) {
  const [internal, setInternal] = useState(defaultValue);
  const current = value ?? internal;
  const change = (next: string) => {
    if (value === undefined) setInternal(next);
    onChange?.(next);
  };
  const inputId = useId();
  const { hour, minute, meridiem } = parseTime(current);
  const [draft, setDraft] = useState<string | null>(null);
  const update = (
    nextHour: number,
    nextMinute: number,
    nextMeridiem: string,
  ) => {
    const next = `${pad(nextMeridiem === "PM" ? (nextHour % 12) + 12 : nextHour % 12)}:${pad(
      nextMinute,
    )}`;
    setDraft(null);
    change(next);
  };

  return (
    <fieldset disabled={disabled} className="ui-time-picker">
      <label htmlFor={inputId}>Time</label>
      <input
        id={inputId}
        className="ui-input"
        type="text"
        inputMode="numeric"
        placeholder="HH:MM"
        value={draft ?? current}
        onBlur={() => setDraft(null)}
        onChange={(event) => {
          const next = event.target.value;
          setDraft(next);
          if (/^([01]\d|2[0-3]):[0-5]\d$/.test(next)) change(next);
        }}
      />
      <div className="ui-time-columns">
        <div>
          <span>Hour</span>
          <div className="ui-time-column" role="group" aria-label="Choose hour">
            {Array.from({ length: 12 }, (_, index) => index + 1).map(
              (option) => (
                <button
                  type="button"
                  aria-pressed={option === hour}
                  className={option === hour ? "is-selected" : ""}
                  key={option}
                  onClick={() => update(option, minute, meridiem)}
                >
                  {pad(option)}
                </button>
              ),
            )}
          </div>
        </div>
        <div>
          <span>Minutes</span>
          <div
            className="ui-time-column"
            role="group"
            aria-label="Choose minutes"
          >
            {[0, 15, 30, 45].map((option) => (
              <button
                type="button"
                aria-pressed={option === minute}
                className={option === minute ? "is-selected" : ""}
                key={option}
                onClick={() => update(hour, option, meridiem)}
              >
                {pad(option)}
              </button>
            ))}
          </div>
        </div>
        <div>
          <span>AM/PM</span>
          <div
            className="ui-time-column"
            role="group"
            aria-label="Choose AM or PM"
          >
            {["AM", "PM"].map((option) => (
              <button
                type="button"
                aria-pressed={option === meridiem}
                className={option === meridiem ? "is-selected" : ""}
                key={option}
                onClick={() => update(hour, minute, option)}
              >
                {option}
              </button>
            ))}
          </div>
        </div>
      </div>
      <p className="text-xs text-ink-muted">
        Type a time or choose hour, minutes, and AM/PM.
      </p>
    </fieldset>
  );
}
