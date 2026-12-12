"use client";

import {
  SetupMultiSelect,
  type SelectedOption,
} from "./setup-multi-select";

export type SelectedMarket = SelectedOption;

type MarketMultiSelectProps = {
  id?: string;
  name?: string;
  value: SelectedMarket[];
  onChange: (value: SelectedMarket[]) => void;
  placeholder?: string;
};

export function MarketMultiSelect(props: MarketMultiSelectProps) {
  return (
    <SetupMultiSelect
      resource="markets"
      noun="markets"
      {...props}
    />
  );
}
