"use client";

import { CalendarInput, type CalendarInputProps } from "./calendar-input";

export function DateTimeInput({
  label = "Date and time",
  ...props
}: Omit<CalendarInputProps, "type">) {
  return <CalendarInput {...props} label={label} type="datetime-local" />;
}
