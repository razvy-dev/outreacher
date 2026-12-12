"use client";

import { CalendarInput, type CalendarInputProps } from "./calendar-input";

export function TimeInput({
  label = "Time",
  ...props
}: Omit<CalendarInputProps, "type">) {
  return <CalendarInput {...props} label={label} type="time" />;
}
