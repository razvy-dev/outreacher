"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/buttons/button";
import { ChoiceChips } from "@/components/inputs/choice-chips";
import { Field } from "@/components/inputs/field";
import { Input } from "@/components/inputs/input";
import { FieldError } from "@/components/setup/setup-ui";
import type { CampaignObjective } from "@/lib/api/generated/types.gen";

const NAME_MAX_LENGTH = 120;

const OBJECTIVE_OPTIONS: { value: CampaignObjective; label: string }[] = [
  { value: "ticket_sales", label: "Ticket sales" },
  { value: "awareness", label: "Awareness" },
  { value: "presale", label: "Presale" },
];

export type CampaignDetailsValues = {
  name: string;
  objective: CampaignObjective | "";
};

type FieldKey = keyof CampaignDetailsValues;
type FieldErrors = Partial<Record<FieldKey, string>>;

const IDS: Record<FieldKey, string> = {
  name: "campaign-name",
  objective: "campaign-objective",
};

const FIELD_ORDER: FieldKey[] = ["name", "objective"];

export const EMPTY_DETAILS: CampaignDetailsValues = {
  name: "",
  objective: "",
};

function validate(values: CampaignDetailsValues): FieldErrors {
  const errors: FieldErrors = {};
  const name = values.name.trim();
  if (!name) {
    errors.name = "Give the campaign a name.";
  } else if (name.length > NAME_MAX_LENGTH) {
    errors.name = `Keep it to ${NAME_MAX_LENGTH} characters or fewer.`;
  }
  if (!values.objective) errors.objective = "Choose the campaign objective.";
  return errors;
}

type CampaignDetailsFormProps = {
  initialValues?: CampaignDetailsValues;
  onSubmit: (values: CampaignDetailsValues) => void;
};

/** Step 1: campaign name and objective. Nothing is sent to the API yet. */
export function CampaignDetailsForm({
  initialValues = EMPTY_DETAILS,
  onSubmit,
}: CampaignDetailsFormProps) {
  const [values, setValues] = useState<CampaignDetailsValues>(initialValues);
  const [errors, setErrors] = useState<FieldErrors>({});

  const update = (patch: Partial<CampaignDetailsValues>) => {
    setValues((current) => ({ ...current, ...patch }));
    setErrors((current) => {
      const next = { ...current };
      for (const key of Object.keys(patch) as FieldKey[]) delete next[key];
      return next;
    });
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const found = validate(values);
    setErrors(found);
    const first = FIELD_ORDER.find((key) => found[key]);
    if (first) {
      document.getElementById(IDS[first])?.focus();
      return;
    }
    onSubmit({ ...values, name: values.name.trim() });
  };

  const errorProps = (key: FieldKey) => ({
    "aria-invalid": errors[key] ? true : undefined,
    "aria-describedby": errors[key] ? `${IDS[key]}-error` : undefined,
  });

  return (
    <form
      noValidate
      onSubmit={handleSubmit}
      className="material-glass flex flex-col gap-5 rounded-2xl border border-border-subtle p-5 sm:p-6"
    >
      <fieldset className="m-0 min-w-0 space-y-5 border-0 p-0">
        <Field
          label="Campaign name"
          htmlFor={IDS.name}
        >
          <Input
            id={IDS.name}
            maxLength={NAME_MAX_LENGTH}
            placeholder="e.g. Summer launch"
            value={values.name}
            onChange={(event) => update({ name: event.target.value })}
            {...errorProps("name")}
          />
          <FieldError
            id={`${IDS.name}-error`}
            message={errors.name}
          />
        </Field>

        <Field
          label="Objective"
          htmlFor={IDS.objective}
        >
          <ChoiceChips
            id={IDS.objective}
            label="Objective"
            options={OBJECTIVE_OPTIONS}
            value={values.objective ? [values.objective] : []}
            onChange={(selected) =>
              update({ objective: selected[selected.length - 1] ?? "" })
            }
          />
          <FieldError
            id={`${IDS.objective}-error`}
            message={errors.objective}
          />
        </Field>
      </fieldset>

      <Button
        type="submit"
        className="self-start"
      >
        Continue
      </Button>
    </form>
  );
}
