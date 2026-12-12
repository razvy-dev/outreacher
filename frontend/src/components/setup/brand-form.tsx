"use client";

import { useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { Plus, Upload, X } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { CustomSelect } from "@/components/inputs/custom-select";
import { Field } from "@/components/inputs/field";
import { Input, Textarea } from "@/components/inputs/input";
import { TagInput } from "@/components/inputs/tag-input";
import { FieldError, Section } from "@/components/setup/setup-ui";
import type { BrandPayload } from "@/hooks/use-brand-setup";
import { ApiError } from "@/lib/api/api-error";
import type { SlangLevel } from "@/lib/api/generated/types.gen";

/** Matches the API's default upload limit (ASSET_MAX_UPLOAD_BYTES, 100 MiB). */
const MAX_FILE_BYTES = 100 * 1024 * 1024;
const MAX_COLORS = 10;
const MAX_FONTS = 10;
const HEX_PATTERN = /^#[0-9a-f]{6}$/i;

const SLANG_UNSET = "unset";

const SLANG_OPTIONS: { value: string; label: string }[] = [
  { value: SLANG_UNSET, label: "Not sure" },
  { value: "none", label: "None: keep it formal" },
  { value: "moderate", label: "Moderate: relaxed, a little slang" },
  { value: "high", label: "High: very casual" },
];

const COLOR_ROLE_OPTIONS: { value: string; label: string }[] = [
  { value: "primary", label: "Primary" },
  { value: "secondary", label: "Secondary" },
  { value: "accent", label: "Accent" },
  { value: "background", label: "Background" },
  { value: "text", label: "Text" },
];

type ColorRow = { key: number; hex: string; role: string };
type FontRow = { key: number; name: string; licenseOk: boolean };

type BrandFormState = {
  voiceDescription: string;
  voiceTags: string[];
  slangLevel: string;
  visualStyle: string;
  colors: ColorRow[];
  fonts: FontRow[];
  logoFiles: File[];
  fontFiles: File[];
  guideFile: File | null;
};

const INITIAL_STATE: BrandFormState = {
  voiceDescription: "",
  voiceTags: [],
  slangLevel: SLANG_UNSET,
  visualStyle: "",
  colors: [],
  fonts: [],
  logoFiles: [],
  fontFiles: [],
  guideFile: null,
};

type FieldKey =
  | "voice"
  | "colors"
  | "fonts"
  | "logoFiles"
  | "fontFiles"
  | "guideFile";

type FieldIssue = { message: string; focusId: string };
type FieldErrors = Partial<Record<FieldKey, FieldIssue>>;

const FIELD_ORDER: FieldKey[] = [
  "voice",
  "colors",
  "fonts",
  "logoFiles",
  "fontFiles",
  "guideFile",
];

const IDS = {
  voice: "brand-voice-description",
  slang: "brand-slang-level",
  visualStyle: "brand-visual-style",
  logoFiles: "brand-logo-files",
  fontFiles: "brand-font-files",
  guideFile: "brand-guide-file",
  colorHex: (key: number) => `brand-color-hex-${key}`,
  colorRole: (key: number) => `brand-color-role-${key}`,
  fontName: (key: number) => `brand-font-name-${key}`,
  fontLicense: (key: number) => `brand-font-license-${key}`,
};

export type BrandFormValues = {
  brand: Omit<BrandPayload, "organization_id">;
  logoFiles: File[];
  fontFiles: File[];
  brandGuideFile: File | null;
};

function oversizedFile(files: File[]): File | undefined {
  return files.find((file) => file.size > MAX_FILE_BYTES);
}

function buildValues(
  state: BrandFormState,
):
  | { ok: true; values: BrandFormValues }
  | { ok: false; errors: FieldErrors } {
  const errors: FieldErrors = {};
  const description = state.voiceDescription.trim();

  if (!description && state.voiceTags.length === 0) {
    errors.voice = {
      message: "Describe the brand voice, or add a few words that capture it.",
      focusId: IDS.voice,
    };
  }

  const badColor = state.colors.find((color) => !HEX_PATTERN.test(color.hex));
  if (badColor) {
    errors.colors = {
      message: "Enter every colour as a hex value, like #1A2B3C.",
      focusId: IDS.colorHex(badColor.key),
    };
  }

  const unnamedFont = state.fonts.find((font) => !font.name.trim());
  if (unnamedFont) {
    errors.fonts = {
      message: "Enter the name of every font, or remove the empty row.",
      focusId: IDS.fontName(unnamedFont.key),
    };
  }

  const fileChecks: [FieldKey, File[], string][] = [
    ["logoFiles", state.logoFiles, IDS.logoFiles],
    ["fontFiles", state.fontFiles, IDS.fontFiles],
    ["guideFile", state.guideFile ? [state.guideFile] : [], IDS.guideFile],
  ];
  for (const [key, files, focusId] of fileChecks) {
    const tooBig = oversizedFile(files);
    if (tooBig) {
      errors[key] = {
        message: `${tooBig.name} is larger than 100 MB.`,
        focusId,
      };
    }
  }

  if (Object.keys(errors).length > 0) {
    return { ok: false, errors };
  }

  const voice: Record<string, unknown> = {};
  if (description) voice.description = description;
  if (state.voiceTags.length > 0) voice.tags = state.voiceTags;

  return {
    ok: true,
    values: {
      brand: {
        voice,
        slang_level:
          state.slangLevel === SLANG_UNSET
            ? null
            : (state.slangLevel as SlangLevel),
        colors: state.colors.map((color) => ({
          hex: color.hex.toUpperCase(),
          role: color.role,
        })),
        fonts: state.fonts.map((font) => ({
          name: font.name.trim(),
          license_ok: font.licenseOk,
        })),
        visual_style: state.visualStyle.trim() || null,
      },
      logoFiles: state.logoFiles,
      fontFiles: state.fontFiles,
      brandGuideFile: state.guideFile,
    },
  };
}

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

type FileListProps = {
  files: File[];
  onRemove: (index: number) => void;
  disabled: boolean;
};

function FileList({ files, onRemove, disabled }: FileListProps) {
  if (files.length === 0) return null;
  return (
    <ul className="space-y-2">
      {files.map((file, index) => (
        <li
          key={`${file.name}-${file.size}-${index}`}
          className="flex items-center justify-between gap-3 text-sm text-ink-secondary"
        >
          <span className="truncate">
            {file.name}{" "}
            <span className="text-ink-muted">({formatSize(file.size)})</span>
          </span>
          <button
            type="button"
            aria-label={`Remove ${file.name}`}
            disabled={disabled}
            onClick={() => onRemove(index)}
            className="shrink-0 rounded-full p-1 text-ink-muted hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand disabled:opacity-50"
          >
            <X
              size={16}
              aria-hidden="true"
            />
          </button>
        </li>
      ))}
    </ul>
  );
}

type FilePickerButtonProps = {
  id: string;
  accept: string;
  multiple?: boolean;
  hasFiles: boolean;
  disabled: boolean;
  onChange: (event: ChangeEvent<HTMLInputElement>) => void;
  "aria-invalid"?: boolean;
  "aria-describedby"?: string;
};

function FilePickerButton({
  id,
  accept,
  multiple = false,
  hasFiles,
  disabled,
  onChange,
  ...ariaProps
}: FilePickerButtonProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const label = multiple
    ? hasFiles
      ? "Add more files"
      : "Choose files"
    : hasFiles
      ? "Replace file"
      : "Choose file";

  return (
    <div className="flex items-center">
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        multiple={multiple}
        disabled={disabled}
        onChange={onChange}
        tabIndex={-1}
        className="sr-only"
      />
      <Button
        id={id}
        variant="secondary"
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
        {...ariaProps}
      >
        <Upload
          size={16}
          aria-hidden="true"
        />
        <span>{label}</span>
      </Button>
    </div>
  );
}

type BrandFormProps = {
  organizationName: string;
  isSaving: boolean;
  onSubmit: (values: BrandFormValues) => Promise<unknown>;
};

export function BrandForm({
  organizationName,
  isSaving,
  onSubmit,
}: BrandFormProps) {
  const [state, setState] = useState<BrandFormState>(INITIAL_STATE);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const nextRowKey = useRef(1);

  const update = (patch: Partial<BrandFormState>, clears: FieldKey[] = []) => {
    setState((current) => ({ ...current, ...patch }));
    if (clears.length === 0) return;
    setErrors((current) => {
      const next = { ...current };
      for (const key of clears) delete next[key];
      return next;
    });
  };

  const addFiles =
    (key: "logoFiles" | "fontFiles") =>
    (event: ChangeEvent<HTMLInputElement>) => {
      const picked = Array.from(event.target.files ?? []);
      // Reset so picking the same file again still fires `change`.
      event.target.value = "";
      if (picked.length === 0) return;
      update({ [key]: [...state[key], ...picked] }, [key]);
    };

  const addColor = () => {
    if (state.colors.length >= MAX_COLORS) return;
    const row: ColorRow = {
      key: nextRowKey.current++,
      hex: "#000000",
      role: state.colors.length === 0 ? "primary" : "secondary",
    };
    update({ colors: [...state.colors, row] });
  };

  const changeColor = (key: number, patch: Partial<ColorRow>) =>
    update(
      {
        colors: state.colors.map((row) =>
          row.key === key ? { ...row, ...patch } : row,
        ),
      },
      ["colors"],
    );

  const addFont = () => {
    if (state.fonts.length >= MAX_FONTS) return;
    const row: FontRow = {
      key: nextRowKey.current++,
      name: "",
      licenseOk: false,
    };
    update({ fonts: [...state.fonts, row] });
  };

  const changeFont = (key: number, patch: Partial<FontRow>) =>
    update(
      {
        fonts: state.fonts.map((row) =>
          row.key === key ? { ...row, ...patch } : row,
        ),
      },
      ["fonts"],
    );

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSaving) return;
    setFormError(null);

    const result = buildValues(state);
    if (!result.ok) {
      setErrors(result.errors);
      const firstInvalid = FIELD_ORDER.find((key) => result.errors[key]);
      if (firstInvalid) {
        const focusId = result.errors[firstInvalid]?.focusId;
        if (focusId) document.getElementById(focusId)?.focus();
      }
      return;
    }
    setErrors({});

    try {
      await onSubmit(result.values);
    } catch (error) {
      setFormError(
        error instanceof ApiError
          ? error.message
          : "Unable to save the brand. Try again.",
      );
    }
  };

  const errorProps = (key: FieldKey) => ({
    "aria-invalid": errors[key] ? true : undefined,
    "aria-describedby": errors[key] ? `${key}-error` : undefined,
  });

  return (
    <form
      noValidate
      onSubmit={handleSubmit}
      className="space-y-6"
    >
      <fieldset
        disabled={isSaving}
        className="min-w-0 space-y-6"
      >
        <Section
          title="Voice"
          description={`How ${organizationName} sounds when it speaks to customers.`}
        >
          <Field
            label="Brand voice"
            htmlFor={IDS.voice}
          >
            <Textarea
              id={IDS.voice}
              rows={4}
              placeholder="Friendly and direct, speaks like a local who knows the best spots"
              value={state.voiceDescription}
              onChange={(event) =>
                update({ voiceDescription: event.target.value }, ["voice"])
              }
              {...errorProps("voice")}
            />
          </Field>

          <Field
            label="Voice keywords"
            htmlFor="brand-voice-tags"
          >
            <TagInput
              id="brand-voice-tags"
              placeholder="Playful, warm, confident… press Enter to add"
              value={state.voiceTags}
              onChange={(voiceTags) => update({ voiceTags }, ["voice"])}
            />
          </Field>
          <FieldError
            id="voice-error"
            message={errors.voice?.message}
          />

          <Field
            label="Slang level"
            htmlFor={IDS.slang}
          >
            <CustomSelect
              id={IDS.slang}
              options={SLANG_OPTIONS}
              value={state.slangLevel}
              onChange={(slangLevel) => update({ slangLevel })}
            />
          </Field>
        </Section>

        <Section
          title="Visual identity"
          description="Colours, fonts and the overall look. Recommended: it keeps generated creatives on brand."
        >
          <div className="space-y-3">
            <p className="text-sm font-medium text-ink-secondary">Colours</p>
            {state.colors.map((color, index) => (
              <div
                key={color.key}
                className="flex flex-wrap items-center gap-3"
              >
                <input
                  type="color"
                  aria-label={`Colour ${index + 1} picker`}
                  value={HEX_PATTERN.test(color.hex) ? color.hex : "#000000"}
                  onChange={(event) =>
                    changeColor(color.key, { hex: event.target.value })
                  }
                  className="h-10 w-12 shrink-0 cursor-pointer rounded-lg border border-border-subtle bg-transparent p-1"
                />
                <div className="w-32">
                  <Input
                    id={IDS.colorHex(color.key)}
                    aria-label={`Colour ${index + 1} hex value`}
                    placeholder="#1A2B3C"
                    maxLength={7}
                    value={color.hex}
                    onChange={(event) =>
                      changeColor(color.key, { hex: event.target.value })
                    }
                    {...errorProps("colors")}
                  />
                </div>
                <div className="w-44">
                  <CustomSelect
                    id={IDS.colorRole(color.key)}
                    aria-label={`Colour ${index + 1} role`}
                    options={COLOR_ROLE_OPTIONS}
                    value={color.role}
                    onChange={(role) => changeColor(color.key, { role })}
                  />
                </div>
                <button
                  type="button"
                  aria-label={`Remove colour ${index + 1}`}
                  onClick={() =>
                    update(
                      {
                        colors: state.colors.filter(
                          (row) => row.key !== color.key,
                        ),
                      },
                      ["colors"],
                    )
                  }
                  className="rounded-full p-1 text-ink-muted hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
                >
                  <X
                    size={16}
                    aria-hidden="true"
                  />
                </button>
              </div>
            ))}
            <FieldError
              id="colors-error"
              message={errors.colors?.message}
            />
            <Button
              variant="secondary"
              onClick={addColor}
              disabled={state.colors.length >= MAX_COLORS}
            >
              <Plus
                size={16}
                aria-hidden="true"
              />
              Add colour
            </Button>
          </div>

          <div className="space-y-3">
            <p className="text-sm font-medium text-ink-secondary">Fonts</p>
            {state.fonts.map((font, index) => (
              <div
                key={font.key}
                className="flex flex-wrap items-center gap-3"
              >
                <div className="min-w-48 flex-1">
                  <Input
                    id={IDS.fontName(font.key)}
                    aria-label={`Font ${index + 1} name`}
                    placeholder="Font name, e.g. Inter"
                    value={font.name}
                    onChange={(event) =>
                      changeFont(font.key, { name: event.target.value })
                    }
                    {...errorProps("fonts")}
                  />
                </div>
                <label
                  htmlFor={IDS.fontLicense(font.key)}
                  className="flex items-center gap-2 text-sm text-ink-secondary"
                >
                  <input
                    id={IDS.fontLicense(font.key)}
                    type="checkbox"
                    checked={font.licenseOk}
                    onChange={(event) =>
                      changeFont(font.key, { licenseOk: event.target.checked })
                    }
                  />
                  I have a licence to use it
                </label>
                <button
                  type="button"
                  aria-label={`Remove font ${index + 1}`}
                  onClick={() =>
                    update(
                      {
                        fonts: state.fonts.filter(
                          (row) => row.key !== font.key,
                        ),
                      },
                      ["fonts"],
                    )
                  }
                  className="rounded-full p-1 text-ink-muted hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
                >
                  <X
                    size={16}
                    aria-hidden="true"
                  />
                </button>
              </div>
            ))}
            <FieldError
              id="fonts-error"
              message={errors.fonts?.message}
            />
            <Button
              variant="secondary"
              onClick={addFont}
              disabled={state.fonts.length >= MAX_FONTS}
            >
              <Plus
                size={16}
                aria-hidden="true"
              />
              Add font
            </Button>
          </div>

          <Field
            label="Visual style"
            htmlFor={IDS.visualStyle}
          >
            <Textarea
              id={IDS.visualStyle}
              rows={3}
              placeholder="Bright, sunny photography with lots of white space"
              value={state.visualStyle}
              onChange={(event) => update({ visualStyle: event.target.value })}
            />
          </Field>
        </Section>

        <Section
          title="Files"
          description="Logos, font files and your brand guide. Each file can be up to 100 MB."
        >
          <Field
            label="Logos"
            htmlFor={IDS.logoFiles}
          >
            <FilePickerButton
              id={IDS.logoFiles}
              accept="image/*"
              multiple
              hasFiles={state.logoFiles.length > 0}
              disabled={isSaving}
              onChange={addFiles("logoFiles")}
              {...errorProps("logoFiles")}
            />
            <FileList
              files={state.logoFiles}
              disabled={isSaving}
              onRemove={(index) =>
                update(
                  {
                    logoFiles: state.logoFiles.filter((_, i) => i !== index),
                  },
                  ["logoFiles"],
                )
              }
            />
            <FieldError
              id="logoFiles-error"
              message={errors.logoFiles?.message}
            />
          </Field>

          <Field
            label="Font files"
            htmlFor={IDS.fontFiles}
          >
            <FilePickerButton
              id={IDS.fontFiles}
              accept=".ttf,.otf,.woff,.woff2"
              multiple
              hasFiles={state.fontFiles.length > 0}
              disabled={isSaving}
              onChange={addFiles("fontFiles")}
              {...errorProps("fontFiles")}
            />
            <FileList
              files={state.fontFiles}
              disabled={isSaving}
              onRemove={(index) =>
                update(
                  {
                    fontFiles: state.fontFiles.filter((_, i) => i !== index),
                  },
                  ["fontFiles"],
                )
              }
            />
            <FieldError
              id="fontFiles-error"
              message={errors.fontFiles?.message}
            />
          </Field>

          <Field
            label="Brand guide"
            htmlFor={IDS.guideFile}
          >
            <FilePickerButton
              id={IDS.guideFile}
              accept="application/pdf"
              hasFiles={state.guideFile !== null}
              disabled={isSaving}
              onChange={(event) => {
                const file = event.target.files?.[0] ?? null;
                event.target.value = "";
                update({ guideFile: file }, ["guideFile"]);
              }}
              {...errorProps("guideFile")}
            />
            <FileList
              files={state.guideFile ? [state.guideFile] : []}
              disabled={isSaving}
              onRemove={() => update({ guideFile: null }, ["guideFile"])}
            />
            <FieldError
              id="guideFile-error"
              message={errors.guideFile?.message}
            />
          </Field>
        </Section>
      </fieldset>

      {formError && (
        <p
          role="alert"
          className="text-sm text-danger"
        >
          {formError}
        </p>
      )}

      <Button
        type="submit"
        disabled={isSaving}
      >
        {isSaving ? "Saving…" : "Save brand"}
      </Button>
    </form>
  );
}
