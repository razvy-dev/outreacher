"use client";

import {
  SetupMultiSelect,
  type SelectedOption,
} from "./setup-multi-select";

export type SelectedCountry = SelectedOption;

type CountryMultiSelectProps = {
  id?: string;
  name?: string;
  value: SelectedCountry[];
  onChange: (value: SelectedCountry[]) => void;
  placeholder?: string;
};

export function CountryMultiSelect(props: CountryMultiSelectProps) {
  return (
    <SetupMultiSelect
      resource="countries"
      noun="countries"
      {...props}
    />
  );
}
