"use client";

import {
  SetupMultiSelect,
  type SelectedOption,
} from "./setup-multi-select";

export type SelectedLanguage = SelectedOption;

type LanguageMultiSelectProps = {
  id?: string;
  name?: string;
  value: SelectedLanguage[];
  onChange: (value: SelectedLanguage[]) => void;
  placeholder?: string;
};

export function LanguageMultiSelect(props: LanguageMultiSelectProps) {
  return (
    <SetupMultiSelect
      resource="languages"
      noun="languages"
      {...props}
    />
  );
}
