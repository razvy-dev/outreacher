"use client";

import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import { FileText, Plus, Upload, X } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { CustomSelect } from "@/components/inputs/custom-select";
import { Field } from "@/components/inputs/field";
import { Input, Textarea } from "@/components/inputs/input";
import { TagInput } from "@/components/inputs/tag-input";
import { FormActions } from "@/components/setup/organization-form";
import { FieldError, Section } from "@/components/setup/setup-ui";
import type { BrandPayload } from "@/hooks/use-brand-setup";
import { ApiError } from "@/lib/api/api-error";
import type {
  AssetPublic,
  BrandPublic,
  SlangLevel,
} from "@/lib/api/generated/types.gen";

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
type FontRow = {
  key: number;
  name: string;
  licenseOk: boolean;
  /** Font file already saved with this entry (edit mode). */
  asset: AssetPublic | null;
  /** New font file picked for this entry; replaces `asset` on save. */
  file: File | null;
};

export type BrandFormState = {
  voiceDescription: string;
  voiceTags: string[];
  slangLevel: string;
  visualStyle: string;
  colors: ColorRow[];
  fonts: FontRow[];
  logoFiles: File[];
  guideFile: File | null;
  /** Files already saved with the brand (edit mode). */
  existingLogos: AssetPublic[];
  /** Saved font files that no font entry points at (older brands). */
  existingFonts: AssetPublic[];
  existingGuide: AssetPublic | null;
};

const INITIAL_STATE: BrandFormState = {
  voiceDescription: "",
  voiceTags: [],
  slangLevel: SLANG_UNSET,
  visualStyle: "",
  colors: [],
  fonts: [],
  logoFiles: [],
  guideFile: null,
  existingLogos: [],
  existingFonts: [],
  existingGuide: null,
};

const SLANG_VALUES = new Set(["none", "moderate", "high"]);

/** Form state for a saved brand. Row keys start at 1 (see `nextRowKey`). */
export function brandToFormState(brand: BrandPublic): BrandFormState {
  const voice = (brand.voice ?? {}) as {
    description?: unknown;
    tags?: unknown;
  };
  const assetsById = new Map(brand.assets.map((asset) => [asset.id, asset]));
  const pick = (ids: string[] | undefined) =>
    (ids ?? []).flatMap((id) => {
      const asset = assetsById.get(id);
      return asset ? [asset] : [];
    });
  const linkedFontIds = new Set(
    (brand.fonts ?? []).flatMap((font) =>
      typeof font.asset_id === "string" ? [font.asset_id] : [],
    ),
  );
  let key = 1;
  return {
    voiceDescription:
      typeof voice.description === "string" ? voice.description : "",
    voiceTags: Array.isArray(voice.tags)
      ? voice.tags.filter((tag): tag is string => typeof tag === "string")
      : [],
    slangLevel:
      brand.slang_level && SLANG_VALUES.has(brand.slang_level)
        ? brand.slang_level
        : SLANG_UNSET,
    visualStyle: brand.visual_style ?? "",
    colors: (brand.colors ?? []).map((color) => ({
      key: key++,
      hex: typeof color.hex === "string" ? color.hex : "#000000",
      role: typeof color.role === "string" ? color.role : "primary",
    })),
    fonts: (brand.fonts ?? []).map((font) => ({
      key: key++,
      name: typeof font.name === "string" ? font.name : "",
      licenseOk: font.license_ok === true,
      asset:
        typeof font.asset_id === "string"
          ? (assetsById.get(font.asset_id) ?? null)
          : null,
      file: null,
    })),
    logoFiles: [],
    guideFile: null,
    existingLogos: pick(brand.logo_asset_ids),
    existingFonts: pick(
      (brand.font_asset_ids ?? []).filter((id) => !linkedFontIds.has(id)),
    ),
    existingGuide: brand.brand_guide_asset_id
      ? (assetsById.get(brand.brand_guide_asset_id) ?? null)
      : null,
  };
}

function serialize(state: BrandFormState): string {
  const files = (items: File[]) =>
    items.map((file) => `${file.name}:${file.size}:${file.lastModified}`);
  return JSON.stringify({
    voiceDescription: state.voiceDescription.trim(),
    voiceTags: state.voiceTags,
    slangLevel: state.slangLevel,
    visualStyle: state.visualStyle.trim(),
    colors: state.colors.map((row) => [row.hex.toUpperCase(), row.role]),
    fonts: state.fonts.map((row) => [
      row.name.trim(),
      row.licenseOk,
      row.asset?.id ?? null,
      row.file ? files([row.file]) : null,
    ]),
    logoFiles: files(state.logoFiles),
    guideFile: state.guideFile ? files([state.guideFile]) : null,
    existingLogos: state.existingLogos.map((asset) => asset.id),
    existingFonts: state.existingFonts.map((asset) => asset.id),
    existingGuide: state.existingGuide?.id ?? null,
  });
}

type FieldKey = "voice" | "colors" | "fonts" | "logoFiles" | "guideFile";

type FieldIssue = { message: string; focusId: string };
type FieldErrors = Partial<Record<FieldKey, FieldIssue>>;

const FIELD_ORDER: FieldKey[] = [
  "voice",
  "colors",
  "fonts",
  "logoFiles",
  "guideFile",
];

const IDS = {
  voice: "brand-voice-description",
  slang: "brand-slang-level",
  visualStyle: "brand-visual-style",
  logoFiles: "brand-logo-files",
  guideFile: "brand-guide-file",
  colorHex: (key: number) => `brand-color-hex-${key}`,
  colorRole: (key: number) => `brand-color-role-${key}`,
  fontName: (key: number) => `brand-font-name-${key}`,
  fontLicense: (key: number) => `brand-font-license-${key}`,
  fontFile: (key: number) => `brand-font-file-${key}`,
};

export type BrandFormValues = {
  brand: Omit<BrandPayload, "organization_id">;
  logoFiles: File[];
  fontFiles: File[];
  brandGuideFile: File | null;
  /** Saved files the user removed (edit mode only). */
  removeLogoAssetIds: string[];
  removeFontAssetIds: string[];
  removeBrandGuide: boolean;
};

function oversizedFile(files: File[]): File | undefined {
  return files.find((file) => file.size > MAX_FILE_BYTES);
}

function buildValues(
  state: BrandFormState,
  initial: BrandFormState,
): { ok: true; values: BrandFormValues } | { ok: false; errors: FieldErrors } {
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

  const bigFont = state.fonts.find(
    (font) => font.file && font.file.size > MAX_FILE_BYTES,
  );
  if (bigFont && !errors.fonts) {
    errors.fonts = {
      message: `${bigFont.file?.name} is larger than 100 MB.`,
      focusId: IDS.fontFile(bigFont.key),
    };
  }

  const fileChecks: [FieldKey, File[], string][] = [
    ["logoFiles", state.logoFiles, IDS.logoFiles],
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

  const fontFiles = state.fonts.flatMap((font) =>
    font.file ? [font.file] : [],
  );
  // A saved font file is removed when its entry is deleted or its file replaced.
  const keptFontIds = new Set([
    ...state.existingFonts.map((asset) => asset.id),
    ...state.fonts.flatMap((font) =>
      font.asset && !font.file ? [font.asset.id] : [],
    ),
  ]);
  const savedFontIds = [
    ...initial.existingFonts.map((asset) => asset.id),
    ...initial.fonts.flatMap((font) => (font.asset ? [font.asset.id] : [])),
  ];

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
        fonts: state.fonts.map((font) => {
          const entry: Record<string, unknown> = {
            name: font.name.trim(),
            license_ok: font.licenseOk,
          };
          if (font.file) {
            // The API turns `file_index` into the saved file's `asset_id`.
            entry.file_index = fontFiles.indexOf(font.file);
          } else if (font.asset) {
            entry.asset_id = font.asset.id;
          }
          return entry;
        }),
        visual_style: state.visualStyle.trim() || null,
      },
      logoFiles: state.logoFiles,
      fontFiles,
      brandGuideFile: state.guideFile,
      removeLogoAssetIds: removedIds(
        initial.existingLogos,
        state.existingLogos,
      ),
      removeFontAssetIds: savedFontIds.filter((id) => !keptFontIds.has(id)),
      // A new guide replaces the old one on the server by itself.
      removeBrandGuide:
        initial.existingGuide !== null &&
        state.existingGuide === null &&
        state.guideFile === null,
    },
  };
}

function removedIds(before: AssetPublic[], after: AssetPublic[]): string[] {
  const kept = new Set(after.map((asset) => asset.id));
  return before.filter((asset) => !kept.has(asset.id)).map((asset) => asset.id);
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
            <X size={16} aria-hidden="true" />
          </button>
        </li>
      ))}
    </ul>
  );
}

type SavedFileListProps = {
  assets: AssetPublic[];
  onRemove: (assetId: string) => void;
  disabled: boolean;
};

/** Files already stored with the brand; removing one takes effect on save. */
function SavedFileList({ assets, onRemove, disabled }: SavedFileListProps) {
  if (assets.length === 0) return null;
  return (
    <ul className="space-y-2">
      {assets.map((asset) => (
        <li
          key={asset.id}
          className="flex items-center justify-between gap-3 rounded-xl border border-border-subtle px-3 py-2 text-sm text-ink-secondary"
        >
          <span className="flex min-w-0 items-center gap-2">
            <FileText
              size={16}
              aria-hidden="true"
              className="shrink-0 text-ink-muted"
            />
            <span className="truncate">{asset.origin}</span>
            <span className="shrink-0 text-ink-muted">
              ({formatSize(asset.size)})
            </span>
            <span className="shrink-0 rounded-full bg-surface-strong/60 px-2 py-0.5 text-xs text-ink-muted">
              Saved
            </span>
          </span>
          <button
            type="button"
            aria-label={`Remove ${asset.origin}`}
            disabled={disabled}
            onClick={() => onRemove(asset.id)}
            className="shrink-0 rounded-full p-1 text-ink-muted hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand disabled:opacity-50"
          >
            <X size={16} aria-hidden="true" />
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
        <Upload size={16} aria-hidden="true" />
        <span>{label}</span>
      </Button>
    </div>
  );
}

type BrandFormProps = {
  organizationName: string;
  initialState?: BrandFormState;
  mode?: "create" | "edit";
  isSaving: boolean;
  onSubmit: (values: BrandFormValues) => Promise<unknown>;
  onDirtyChange?: (dirty: boolean) => void;
};

export function BrandForm({
  organizationName,
  initialState = INITIAL_STATE,
  mode = "create",
  isSaving,
  onSubmit,
  onDirtyChange,
}: BrandFormProps) {
  const [state, setState] = useState<BrandFormState>(initialState);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const nextRowKey = useRef(
    initialState.colors.length + initialState.fonts.length + 1,
  );

  const baseline = useMemo(() => serialize(initialState), [initialState]);
  const isDirty = serialize(state) !== baseline;
  const isEdit = mode === "edit";

  useEffect(() => {
    onDirtyChange?.(isDirty);
  }, [isDirty, onDirtyChange]);

  const update = (patch: Partial<BrandFormState>, clears: FieldKey[] = []) => {
    setState((current) => ({ ...current, ...patch }));
    setFormError(null);
    if (clears.length === 0) return;
    setErrors((current) => {
      const next = { ...current };
      for (const key of clears) delete next[key];
      return next;
    });
  };

  const addFiles =
    (key: "logoFiles") => (event: ChangeEvent<HTMLInputElement>) => {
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
      asset: null,
      file: null,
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

    const result = buildValues(state, initialState);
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
    <form noValidate onSubmit={handleSubmit} className="space-y-6">
      <fieldset disabled={isSaving} className="min-w-0 space-y-6">
        <Section
          title="Voice"
          description={`How ${organizationName} sounds when it speaks to customers.`}
        >
          <Field label="Brand voice" htmlFor={IDS.voice}>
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

          <Field label="Voice keywords" htmlFor="brand-voice-tags">
            <TagInput
              id="brand-voice-tags"
              placeholder="Playful, warm, confident… press Enter to add"
              value={state.voiceTags}
              onChange={(voiceTags) => update({ voiceTags }, ["voice"])}
            />
          </Field>
          <FieldError id="voice-error" message={errors.voice?.message} />

          <Field label="Slang level" htmlFor={IDS.slang}>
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
                  <X size={16} aria-hidden="true" />
                </button>
              </div>
            ))}
            <FieldError id="colors-error" message={errors.colors?.message} />
            <Button
              variant="secondary"
              onClick={addColor}
              disabled={state.colors.length >= MAX_COLORS}
            >
              <Plus size={16} aria-hidden="true" />
              Add colour
            </Button>
          </div>

          <div className="space-y-3">
            <p className="text-sm font-medium text-ink-secondary">Fonts</p>
            {state.fonts.map((font, index) => (
              <div key={font.key} className="flex flex-wrap items-center gap-3">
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
                <div className="flex w-full flex-wrap items-center gap-3">
                  <FilePickerButton
                    id={IDS.fontFile(font.key)}
                    accept=".ttf,.otf,.woff,.woff2"
                    hasFiles={font.file !== null || font.asset !== null}
                    disabled={isSaving}
                    onChange={(event) => {
                      const file = event.target.files?.[0] ?? null;
                      event.target.value = "";
                      if (file) changeFont(font.key, { file });
                    }}
                    {...errorProps("fonts")}
                  />
                  {font.file ? (
                    <span className="text-sm text-ink-secondary">
                      {font.file.name} ({formatSize(font.file.size)})
                    </span>
                  ) : font.asset ? (
                    <span className="text-sm text-ink-secondary">
                      {font.asset.origin} ({formatSize(font.asset.size)}) ·
                      Saved
                    </span>
                  ) : (
                    <span className="text-sm text-ink-muted">
                      Optional: add the file so creatives can use this font.
                    </span>
                  )}
                </div>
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
                  <X size={16} aria-hidden="true" />
                </button>
              </div>
            ))}
            <SavedFileList
              assets={state.existingFonts}
              disabled={isSaving}
              onRemove={(assetId) =>
                update({
                  existingFonts: state.existingFonts.filter(
                    (asset) => asset.id !== assetId,
                  ),
                })
              }
            />
            <FieldError id="fonts-error" message={errors.fonts?.message} />
            <Button
              variant="secondary"
              onClick={addFont}
              disabled={state.fonts.length >= MAX_FONTS}
            >
              <Plus size={16} aria-hidden="true" />
              Add font
            </Button>
          </div>

          <Field label="Visual style" htmlFor={IDS.visualStyle}>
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
          description="Logos and your brand guide. Font files are added to each font above. Each file can be up to 100 MB."
        >
          <Field label="Logos" htmlFor={IDS.logoFiles}>
            <FilePickerButton
              id={IDS.logoFiles}
              accept="image/*"
              multiple
              hasFiles={state.logoFiles.length > 0}
              disabled={isSaving}
              onChange={addFiles("logoFiles")}
              {...errorProps("logoFiles")}
            />
            <SavedFileList
              assets={state.existingLogos}
              disabled={isSaving}
              onRemove={(assetId) =>
                update({
                  existingLogos: state.existingLogos.filter(
                    (asset) => asset.id !== assetId,
                  ),
                })
              }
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

          <Field label="Brand guide" htmlFor={IDS.guideFile}>
            <FilePickerButton
              id={IDS.guideFile}
              accept="application/pdf"
              hasFiles={state.guideFile !== null}
              disabled={isSaving}
              onChange={(event) => {
                const file = event.target.files?.[0] ?? null;
                event.target.value = "";
                if (!file) return;
                // Only one guide is kept: a new file replaces the saved one.
                update({ guideFile: file, existingGuide: null }, ["guideFile"]);
              }}
              {...errorProps("guideFile")}
            />
            <SavedFileList
              assets={state.existingGuide ? [state.existingGuide] : []}
              disabled={isSaving}
              onRemove={() => update({ existingGuide: null })}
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
        <p role="alert" className="text-sm text-danger">
          {formError}
        </p>
      )}

      <FormActions
        isEdit={isEdit}
        isDirty={isDirty}
        isSaving={isSaving}
        submitLabel={isEdit ? "Save changes" : "Save brand"}
        onDiscard={() => {
          setState(initialState);
          setErrors({});
          setFormError(null);
        }}
      />
    </form>
  );
}
