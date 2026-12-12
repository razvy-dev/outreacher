"use client";

import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Input } from "@/components/inputs/input";
import {
  IndustryMultiSelect,
  type SelectedIndustry,
} from "@/components/inputs/industry-multi-select";
import {
  CountryMultiSelect,
  type SelectedCountry,
} from "@/components/inputs/country-multi-select";
import {
  LanguageMultiSelect,
  type SelectedLanguage,
} from "@/components/inputs/language-multi-select";
import { FieldError } from "@/components/setup/setup-ui";
import { useCountryDefaultLanguage } from "@/hooks/use-organization-setup";
import { ApiError } from "@/lib/api/api-error";
import type { OrganizationCreate } from "@/lib/api/generated/types.gen";

/** The API stores one value per field, so a new pick replaces the old one. */
function keepLast<T>(items: T[]): T[] {
  return items.slice(-1);
}

export type OrganizationFormState = {
  name: string;
  website: string;
  industries: SelectedIndustry[];
  countries: SelectedCountry[];
  languages: SelectedLanguage[];
};

const EMPTY_STATE: OrganizationFormState = {
  name: "",
  website: "",
  industries: [],
  countries: [],
  languages: [],
};

type FieldKey = "name" | "website" | "industries" | "countries" | "languages";
type FieldErrors = Partial<Record<FieldKey, string>>;

const FIELD_ORDER: FieldKey[] = [
  "name",
  "website",
  "industries",
  "countries",
  "languages",
];

const IDS: Record<FieldKey, string> = {
  name: "org-name",
  website: "org-website",
  industries: "org-industries",
  countries: "org-countries",
  languages: "org-languages",
};

function isValidUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

function buildPayload(
  state: OrganizationFormState,
):
  | { ok: true; payload: OrganizationCreate }
  | { ok: false; errors: FieldErrors } {
  const errors: FieldErrors = {};
  const name = state.name.trim();
  const website = state.website.trim();

  if (!name) errors.name = "Enter the organization name.";
  if (!website) {
    errors.website = "Enter the organization website.";
  } else if (!isValidUrl(website)) {
    errors.website = "Enter a full address, like https://acme.com.";
  }
  if (state.industries.length === 0) errors.industries = "Select an industry.";
  if (state.countries.length === 0) {
    errors.countries = "Select the home country.";
  }
  if (state.languages.length === 0) {
    errors.languages = "Select at least one language.";
  }

  if (Object.keys(errors).length > 0) return { ok: false, errors };

  return {
    ok: true,
    payload: {
      name,
      website,
      industry_code: state.industries[0].code,
      home_country_code: state.countries[0].code,
      primary_language_code: state.languages[0].code,
      additional_language_codes: state.languages
        .slice(1)
        .map((item) => item.code),
    },
  };
}

function serialize(state: OrganizationFormState): string {
  return JSON.stringify([
    state.name.trim(),
    state.website.trim(),
    state.industries.map((item) => item.code),
    state.countries.map((item) => item.code),
    state.languages.map((item) => item.code),
  ]);
}

type OrganizationFormProps = {
  initialState?: OrganizationFormState;
  mode?: "create" | "edit";
  isSaving: boolean;
  /** Disables the whole form, e.g. after onboarding saved and is redirecting. */
  locked?: boolean;
  submitLabel?: string;
  onSubmit: (payload: OrganizationCreate) => Promise<unknown>;
  onDirtyChange?: (dirty: boolean) => void;
};

export function OrganizationForm({
  initialState = EMPTY_STATE,
  mode = "create",
  isSaving,
  locked = false,
  submitLabel,
  onSubmit,
  onDirtyChange,
}: OrganizationFormProps) {
  const [state, setState] = useState(initialState);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);

  const autoLanguageRef = useRef<{
    countryCode: string;
    languageCode: string;
  } | null>(null);

  const baseline = useMemo(() => serialize(initialState), [initialState]);
  const isDirty = serialize(state) !== baseline;
  const isEdit = mode === "edit";

  useEffect(() => {
    onDirtyChange?.(isDirty);
  }, [isDirty, onDirtyChange]);

  // Picking a home country pre-selects its primary language (new setups only).
  const selectedCountryCode = isEdit
    ? null
    : (state.countries[0]?.code ?? null);
  const defaultLanguage = useCountryDefaultLanguage(selectedCountryCode).data;

  useEffect(() => {
    if (!selectedCountryCode || !defaultLanguage) return;
    const previous = autoLanguageRef.current;
    if (
      previous?.countryCode === selectedCountryCode &&
      previous.languageCode === defaultLanguage.glottocode
    ) {
      return;
    }
    autoLanguageRef.current = {
      countryCode: selectedCountryCode,
      languageCode: defaultLanguage.glottocode,
    };
    const option: SelectedLanguage = {
      code: defaultLanguage.glottocode,
      label: defaultLanguage.name,
    };
    setState((current) => ({
      ...current,
      languages: [
        option,
        ...current.languages.filter(
          (item) =>
            item.code !== option.code && item.code !== previous?.languageCode,
        ),
      ],
    }));
  }, [selectedCountryCode, defaultLanguage]);

  const update = (key: FieldKey, patch: Partial<OrganizationFormState>) => {
    setState((current) => ({ ...current, ...patch }));
    setFormError(null);
    setErrors((current) => {
      const next = { ...current };
      delete next[key];
      return next;
    });
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSaving || locked) return;
    setFormError(null);

    const result = buildPayload(state);
    if (!result.ok) {
      setErrors(result.errors);
      const firstInvalid = FIELD_ORDER.find((key) => result.errors[key]);
      if (firstInvalid) document.getElementById(IDS[firstInvalid])?.focus();
      return;
    }
    setErrors({});

    try {
      await onSubmit(result.payload);
    } catch (error) {
      setFormError(
        error instanceof ApiError
          ? error.message
          : "Unable to save the organization. Try again.",
      );
    }
  };

  const errorProps = (key: FieldKey) => ({
    "aria-invalid": errors[key] ? true : undefined,
    "aria-describedby": errors[key] ? `${IDS[key]}-error` : undefined,
  });

  const disabled = isSaving || locked;

  return (
    <form
      noValidate
      onSubmit={handleSubmit}
      className="flex flex-col gap-5"
    >
      <fieldset
        disabled={disabled}
        className="m-0 min-w-0 space-y-5 border-0 p-0"
      >
        <Field
          label="Organization name"
          htmlFor={IDS.name}
        >
          <Input
            id={IDS.name}
            name="name"
            placeholder="Acme Inc."
            maxLength={255}
            value={state.name}
            onChange={(event) => update("name", { name: event.target.value })}
            {...errorProps("name")}
          />
          <FieldError
            id={`${IDS.name}-error`}
            message={errors.name}
          />
        </Field>

        <Field
          label="Website"
          htmlFor={IDS.website}
        >
          <Input
            id={IDS.website}
            name="website"
            type="url"
            placeholder="https://acme.com"
            value={state.website}
            onChange={(event) =>
              update("website", { website: event.target.value })
            }
            {...errorProps("website")}
          />
          <FieldError
            id={`${IDS.website}-error`}
            message={errors.website}
          />
        </Field>

        <Field
          label="Industry"
          htmlFor={IDS.industries}
        >
          <IndustryMultiSelect
            placeholder="Select an industry"
            id={IDS.industries}
            name="industries"
            value={state.industries}
            onChange={(value) =>
              update("industries", { industries: keepLast(value) })
            }
          />
          <FieldError
            id={`${IDS.industries}-error`}
            message={errors.industries}
          />
        </Field>

        <Field
          label="Home country"
          htmlFor={IDS.countries}
        >
          <CountryMultiSelect
            placeholder="Select a country"
            id={IDS.countries}
            name="countries"
            value={state.countries}
            onChange={(value) =>
              update("countries", { countries: keepLast(value) })
            }
          />
          <FieldError
            id={`${IDS.countries}-error`}
            message={errors.countries}
          />
        </Field>

        <Field
          label="Languages"
          htmlFor={IDS.languages}
        >
          <LanguageMultiSelect
            placeholder="Select languages"
            id={IDS.languages}
            name="languages"
            value={state.languages}
            onChange={(value) => update("languages", { languages: value })}
          />
          <p className="text-xs text-ink-muted">
            The first language is the primary one. The country&apos;s main
            language is selected automatically; add others as needed.
          </p>
          <FieldError
            id={`${IDS.languages}-error`}
            message={errors.languages}
          />
        </Field>
      </fieldset>

      {formError && (
        <p
          role="alert"
          className="text-sm text-danger"
        >
          {formError}
        </p>
      )}

      <FormActions
        isEdit={isEdit}
        isDirty={isDirty}
        isSaving={isSaving}
        disabled={locked}
        submitLabel={
          submitLabel ?? (isEdit ? "Save changes" : "Save organization")
        }
        onDiscard={() => {
          setState(initialState);
          setErrors({});
          setFormError(null);
        }}
      />
    </form>
  );
}

type FormActionsProps = {
  isEdit: boolean;
  isDirty: boolean;
  isSaving: boolean;
  disabled?: boolean;
  submitLabel: string;
  onDiscard: () => void;
};

/**
 * Submit row shared by the setup and settings forms. In edit mode the save
 * button is enabled only when something changed, next to a discard button.
 */
export function FormActions({
  isEdit,
  isDirty,
  isSaving,
  disabled = false,
  submitLabel,
  onDiscard,
}: FormActionsProps) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <Button
        type="submit"
        disabled={disabled || isSaving || (isEdit && !isDirty)}
      >
        {isSaving ? "Saving…" : submitLabel}
      </Button>
      {isEdit && isDirty && !isSaving && (
        <Button
          variant="secondary"
          onClick={onDiscard}
        >
          Discard changes
        </Button>
      )}
      {isEdit && isDirty && !isSaving && (
        <span className="text-sm text-ink-muted">Unsaved changes</span>
      )}
    </div>
  );
}
