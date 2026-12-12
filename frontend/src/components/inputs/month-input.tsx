"use client";

import { CalendarInput, type CalendarInputProps } from "./calendar-input";

export function MonthInput({
  label = "Month",
  ...props
}: Omit<CalendarInputProps, "type">) {
  return <CalendarInput {...props} label={label} type="month" />;
}
