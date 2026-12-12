"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/buttons/button";
import { DateInput } from "@/components/inputs/date-input";
import { FieldError } from "@/components/setup/setup-ui";

export type CampaignScheduleValues = {
  startDate: string;
  endDate: string;
};

type FieldKey = keyof CampaignScheduleValues;
type FieldErrors = Partial<Record<FieldKey, string>>;

const IDS: Record<FieldKey, string> = {
  startDate: "campaign-start-date",
  endDate: "campaign-end-date",
};

const FIELD_ORDER: FieldKey[] = ["startDate", "endDate"];

export const EMPTY_SCHEDULE: CampaignScheduleValues = {
  startDate: "",
  endDate: "",
};

function validate(values: CampaignScheduleValues): FieldErrors {
  const errors: FieldErrors = {};
  if (!values.startDate) errors.startDate = "Choose a start date.";
  if (!values.endDate) {
    errors.endDate = "Choose an end date.";
  } else if (values.startDate && values.endDate < values.startDate) {
    errors.endDate = "The end date can't be before the start date.";
  }
  return errors;
}

type CampaignFormProps = {
  onSubmit: (values: CampaignScheduleValues) => Promise<unknown> | unknown;
  onBack: () => void;
  initialValues?: CampaignScheduleValues;
  isSaving?: boolean;
  formError?: string | null;
};

/** Step 3: when the campaign runs; saved on the campaign before opening the calendar. */
export function CampaignForm({
  onSubmit,
  onBack,
  initialValues = EMPTY_SCHEDULE,
  isSaving = false,
  formError = null,
}: CampaignFormProps) {
  const [values, setValues] = useState<CampaignScheduleValues>(initialValues);
  const [errors, setErrors] = useState<FieldErrors>({});

  const update = (patch: Partial<CampaignScheduleValues>) => {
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
    await onSubmit(values);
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
        className="m-0 grid min-w-0 gap-5 border-0 p-0 sm:grid-cols-2"
      >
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
      </fieldset>

      {formError && (
        <p
          role="alert"
          className="text-sm text-danger"
        >
          {formError}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant="ghost"
          disabled={isSaving}
          onClick={onBack}
        >
          Back
        </Button>
        <Button
          type="submit"
          disabled={isSaving}
        >
          {isSaving ? "Saving…" : "Save schedule"}
        </Button>
      </div>
    </form>
  );
}
