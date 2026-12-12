"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { FileText, Upload, X } from "lucide-react";
import { Button } from "@/components/buttons/button";
import {
  CountryMultiSelect,
  type SelectedCountry,
} from "@/components/inputs/country-multi-select";
import { Field } from "@/components/inputs/field";
import { Textarea } from "@/components/inputs/input";
import {
  LanguageMultiSelect,
  type SelectedLanguage,
} from "@/components/inputs/language-multi-select";
import { FieldError } from "@/components/setup/setup-ui";
import { useAsset } from "@/hooks/use-campaigns";
import { useCountryDefaultLanguage } from "@/hooks/use-organization-setup";

export type CampaignSourceValues = {
  country: SelectedCountry[];
  language: SelectedLanguage[];
  originalText: string;
  /** Files already stored for this campaign. */
  savedAssetIds: string[];
  /** Files picked in this session; uploaded when the step is saved. */
  newFiles: File[];
};

export type SourceFieldKey = "country" | "language" | "originalText" | "files";
export type SourceErrors = Partial<Record<SourceFieldKey, string>>;

export const EMPTY_SOURCE: CampaignSourceValues = {
  country: [],
  language: [],
  originalText: "",
  savedAssetIds: [],
  newFiles: [],
};

const IDS: Record<SourceFieldKey, string> = {
  country: "campaign-country",
  language: "campaign-language",
  originalText: "campaign-original-text",
  files: "campaign-files",
};

const FIELD_ORDER: SourceFieldKey[] = [
  "country",
  "language",
  "originalText",
  "files",
];

function validate(values: CampaignSourceValues): SourceErrors {
  const errors: SourceErrors = {};
  if (values.country.length === 0) {
    errors.country = "Choose the country the campaign comes from.";
  }
  if (values.language.length === 0) {
    errors.language = "Choose the language of the original campaign.";
  }
  if (!values.originalText.trim()) {
    errors.originalText = "Paste the original campaign text.";
  }
  return errors;
}

function SavedFile({
  assetId,
  onRemove,
  disabled,
}: {
  assetId: string;
  onRemove: () => void;
  disabled: boolean;
}) {
  const asset = useAsset(assetId);
  return (
    <FileRow
      name={asset.data?.origin ?? "Saved file"}
      note="Saved"
      onRemove={onRemove}
      disabled={disabled}
    />
  );
}

function FileRow({
  name,
  note,
  onRemove,
  disabled,
}: {
  name: string;
  note: string;
  onRemove: () => void;
  disabled: boolean;
}) {
  return (
    <li className="flex items-center gap-3 rounded-lg border border-border-subtle px-3 py-2 text-sm">
      <FileText
        size={16}
        aria-hidden="true"
        className="shrink-0 text-ink-secondary"
      />
      <span className="min-w-0 flex-1 truncate text-ink">{name}</span>
      <span className="shrink-0 text-xs text-ink-secondary">{note}</span>
      <button
        type="button"
        aria-label={`Remove ${name}`}
        disabled={disabled}
        onClick={onRemove}
        className="grid size-7 shrink-0 cursor-pointer place-items-center rounded-md text-ink-secondary transition-colors hover:text-ink focus-visible:outline-2 focus-visible:outline-brand disabled:cursor-not-allowed disabled:opacity-50"
      >
        <X
          size={14}
          aria-hidden="true"
        />
      </button>
    </li>
  );
}

type CampaignSourceFormProps = {
  initialValues?: CampaignSourceValues;
  isSaving: boolean;
  /** Errors the API reported for these fields on the last attempt. */
  serverErrors?: SourceErrors;
  /** Error that does not belong to a single field. */
  formError?: string | null;
  submitLabel: string;
  /** Receives the current values so going back does not lose them. */
  onBack: (values: CampaignSourceValues) => void;
  onSubmit: (values: CampaignSourceValues) => Promise<unknown>;
};

/** Step 2: where the original campaign comes from; saved on submit. */
export function CampaignSourceForm({
  initialValues = EMPTY_SOURCE,
  isSaving,
  serverErrors = {},
  formError = null,
  submitLabel,
  onBack,
  onSubmit,
}: CampaignSourceFormProps) {
  const [values, setValues] = useState<CampaignSourceValues>(initialValues);
  const [errors, setErrors] = useState<SourceErrors>({});
  const filePicker = useRef<HTMLInputElement>(null);
  const languageTouched = useRef(initialValues.language.length > 0);

  const update = (
    patch: Partial<CampaignSourceValues>,
    cleared: SourceFieldKey[],
  ) => {
    setValues((current) => ({ ...current, ...patch }));
    setErrors((current) => {
      const next = { ...current };
      for (const key of cleared) delete next[key];
      return next;
    });
  };

  // Picking the country pre-selects its main language until the user chooses one.
  const countryCode = values.country[0]?.code ?? null;
  const defaultLanguage = useCountryDefaultLanguage(countryCode).data;
  useEffect(() => {
    if (!defaultLanguage || languageTouched.current) return;
    setValues((current) => ({
      ...current,
      language: [{ code: defaultLanguage.glottocode, label: defaultLanguage.name }],
    }));
  }, [defaultLanguage]);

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

  const addFiles = (picked: FileList | null) => {
    if (!picked || picked.length === 0) return;
    update({ newFiles: [...values.newFiles, ...Array.from(picked)] }, ["files"]);
    if (filePicker.current) filePicker.current.value = "";
  };

  const messageFor = (key: SourceFieldKey) =>
    errors[key] ?? serverErrors[key];

  const errorProps = (key: SourceFieldKey) => ({
    "aria-invalid": messageFor(key) ? true : undefined,
    "aria-describedby": messageFor(key) ? `${IDS[key]}-error` : undefined,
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
        <div className="grid gap-5 sm:grid-cols-2">
          <Field
            label="Source country"
            htmlFor={IDS.country}
          >
            <CountryMultiSelect
              id={IDS.country}
              placeholder="Select a country"
              value={values.country}
              onChange={(selected) =>
                update({ country: selected.slice(-1) }, ["country"])
              }
            />
            <FieldError
              id={`${IDS.country}-error`}
              message={messageFor("country")}
            />
          </Field>
          <Field
            label="Source language"
            htmlFor={IDS.language}
          >
            <LanguageMultiSelect
              id={IDS.language}
              placeholder="Select a language"
              value={values.language}
              onChange={(selected) => {
                languageTouched.current = true;
                update({ language: selected.slice(-1) }, ["language"]);
              }}
            />
            <FieldError
              id={`${IDS.language}-error`}
              message={messageFor("language")}
            />
          </Field>
        </div>

        <Field
          label="Original campaign text"
          htmlFor={IDS.originalText}
        >
          <Textarea
            id={IDS.originalText}
            rows={7}
            placeholder="Paste the copy, script or brief of the campaign you want to rebuild"
            value={values.originalText}
            onChange={(event) =>
              update({ originalText: event.target.value }, ["originalText"])
            }
            {...errorProps("originalText")}
          />
          <FieldError
            id={`${IDS.originalText}-error`}
            message={messageFor("originalText")}
          />
        </Field>

        <Field
          label="Reference files (optional)"
          htmlFor={IDS.files}
        >
          <input
            ref={filePicker}
            id={IDS.files}
            type="file"
            multiple
            hidden
            onChange={(event) => addFiles(event.target.files)}
          />
          <Button
            type="button"
            variant="secondary"
            onClick={() => filePicker.current?.click()}
            {...errorProps("files")}
          >
            <Upload
              size={16}
              aria-hidden="true"
            />
            Add files
          </Button>
          {(values.savedAssetIds.length > 0 || values.newFiles.length > 0) && (
            <ul className="space-y-2">
              {values.savedAssetIds.map((assetId) => (
                <SavedFile
                  key={assetId}
                  assetId={assetId}
                  disabled={isSaving}
                  onRemove={() =>
                    update(
                      {
                        savedAssetIds: values.savedAssetIds.filter(
                          (id) => id !== assetId,
                        ),
                      },
                      ["files"],
                    )
                  }
                />
              ))}
              {values.newFiles.map((file, index) => (
                <FileRow
                  key={`${file.name}-${file.size}-${file.lastModified}-${index}`}
                  name={file.name}
                  note="Not saved yet"
                  disabled={isSaving}
                  onRemove={() =>
                    update(
                      {
                        newFiles: values.newFiles.filter(
                          (_, position) => position !== index,
                        ),
                      },
                      ["files"],
                    )
                  }
                />
              ))}
            </ul>
          )}
          <FieldError
            id={`${IDS.files}-error`}
            message={messageFor("files")}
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

      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant="ghost"
          disabled={isSaving}
          onClick={() => onBack(values)}
        >
          Back
        </Button>
        <Button
          type="submit"
          disabled={isSaving}
        >
          {isSaving ? "Saving…" : submitLabel}
        </Button>
      </div>
    </form>
  );
}
