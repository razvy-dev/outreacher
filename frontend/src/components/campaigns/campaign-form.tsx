"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/buttons/button";
import { DateInput } from "@/components/inputs/date-input";
import { Field } from "@/components/inputs/field";
import { Input } from "@/components/inputs/input";
import { FieldError } from "@/components/setup/setup-ui";

const NAME_MAX_LENGTH = 120;

export type CampaignFormValues = {
  name: string;
  startDate: string;
  endDate: string;
};

type FieldKey = keyof CampaignFormValues;
type FieldErrors = Partial<Record<FieldKey, string>>;

const IDS: Record<FieldKey, string> = {
  name: "campaign-name",
  startDate: "campaign-start-date",
  endDate: "campaign-end-date",
};

const FIELD_ORDER: FieldKey[] = ["name", "startDate", "endDate"];

function validate(values: CampaignFormValues): FieldErrors {
  const errors: FieldErrors = {};
  const name = values.name.trim();
  if (!name) {
    errors.name = "Give the campaign a name.";
  } else if (name.length > NAME_MAX_LENGTH) {
    errors.name = `Keep it to ${NAME_MAX_LENGTH} characters or fewer.`;
  }
  if (!values.startDate) errors.startDate = "Choose a start date.";
  if (!values.endDate) {
    errors.endDate = "Choose an end date.";
  } else if (values.startDate && values.endDate < values.startDate) {
    errors.endDate = "The end date can't be before the start date.";
  }
  return errors;
}

type CampaignFormProps = {
  isSaving?: boolean;
  onSubmit: (values: CampaignFormValues) => Promise<unknown> | void;
  initialValues?: CampaignFormValues;
};

export function CampaignForm({
  isSaving = false,
  onSubmit,
  initialValues = { name: "", startDate: "", endDate: "" },
}: CampaignFormProps) {
  const [values, setValues] = useState<CampaignFormValues>(initialValues);
  const [errors, setErrors] = useState<FieldErrors>({});

  const update = (patch: Partial<CampaignFormValues>) => {
    setValues((current) => ({ ...current, ...patch }));
    setErrors((current) => {
      const next = { ...current };
      for (const key of Object.keys(patch) as FieldKey[]) delete next[key];
      // The end date's error depends on the start date.
      if ("startDate" in patch) delete next.endDate;
      return next;
    });
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSaving) return;
    const found = validate(values);
    setErrors(found);
    const first = FIELD_ORDER.find((key) => found[key]);
    if (first) {
      document.getElementById(IDS[first])?.focus();
      return;
    }
    await onSubmit({ ...values, name: values.name.trim() });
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
      <fieldset
        disabled={isSaving}
        className="m-0 min-w-0 space-y-5 border-0 p-0"
      >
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

        <div className="grid gap-5 sm:grid-cols-2">
          <div className="min-w-0 space-y-2">
            <DateInput
              id={IDS.startDate}
              label="Start date"
              value={values.startDate}
              onChange={(event) => update({ startDate: event.target.value })}
              {...errorProps("startDate")}
            />
            <FieldError
              id={`${IDS.startDate}-error`}
              message={errors.startDate}
            />
          </div>
          <div className="min-w-0 space-y-2">
            <DateInput
              id={IDS.endDate}
              label="End date"
              value={values.endDate}
              min={values.startDate || undefined}
              onChange={(event) => update({ endDate: event.target.value })}
              {...errorProps("endDate")}
            />
            <FieldError
              id={`${IDS.endDate}-error`}
              message={errors.endDate}
            />
          </div>
        </div>
      </fieldset>

      <Button
        type="submit"
        disabled={isSaving}
        className="self-start"
      >
        {isSaving ? "Saving…" : "Create campaign"}
      </Button>
    </form>
  );
}
