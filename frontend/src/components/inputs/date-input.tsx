"use client";

import { CalendarInput, type CalendarInputProps } from "./calendar-input";

export function DateInput({
  label = "Date",
  ...props
}: Omit<CalendarInputProps, "type">) {
  return <CalendarInput {...props} label={label} type="date" />;
}
