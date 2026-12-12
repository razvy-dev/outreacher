"use client";

import {
  SetupMultiSelect,
  type SelectedOption,
} from "./setup-multi-select";

export type SelectedIndustry = SelectedOption;

type IndustryMultiSelectProps = {
  id?: string;
  name?: string;
  value: SelectedIndustry[];
  onChange: (value: SelectedIndustry[]) => void;
  placeholder?: string;
};

export function IndustryMultiSelect(props: IndustryMultiSelectProps) {
  return (
    <SetupMultiSelect
      resource="industries"
      noun="industries"
      {...props}
    />
  );
}
