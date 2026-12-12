"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";
import { ChoiceChips, type ChoiceOption } from "@/components/inputs/choice-chips";
import { CustomSelect } from "@/components/inputs/custom-select";
import { Field } from "@/components/inputs/field";
import {
  IndustryMultiSelect,
  type SelectedIndustry,
} from "@/components/inputs/industry-multi-select";
import { Input } from "@/components/inputs/input";
import {
  LanguageMultiSelect,
  type SelectedLanguage,
} from "@/components/inputs/language-multi-select";
import { TagInput } from "@/components/inputs/tag-input";
import { FormActions } from "@/components/setup/organization-form";
import { FieldError, Section } from "@/components/setup/setup-ui";
import { ApiError } from "@/lib/api/api-error";
import type {
  DiscoveryChannel,
  GroupType,
  IcpCreate,
  IcpPublic,
  Payer,
  Platform,
  PurchasingPower,
} from "@/lib/api/generated/types.gen";

export const PURCHASING_POWER_OPTIONS: { value: PurchasingPower; label: string }[] = [
  { value: "unknown", label: "Not sure" },
  { value: "low", label: "Low" },
  { value: "low_medium", label: "Low to medium" },
  { value: "medium", label: "Medium" },
  { value: "medium_high", label: "Medium to high" },
  { value: "high", label: "High" },
];

const PAYER_OPTIONS: { value: Payer; label: string }[] = [
  { value: "unknown", label: "Not sure" },
  { value: "self", label: "They pay themselves" },
  { value: "parents", label: "Their parents" },
  { value: "employer", label: "Their employer" },
  { value: "other", label: "Someone else" },
];

const GROUP_TYPE_OPTIONS: ChoiceOption<GroupType>[] = [
  { value: "solo", label: "Solo" },
  { value: "couple", label: "Couple" },
  { value: "friends", label: "Friends" },
  { value: "family", label: "Family" },
  { value: "other", label: "Other" },
];

export const PLATFORM_OPTIONS: ChoiceOption<Platform>[] = [
  { value: "tiktok", label: "TikTok" },
  { value: "instagram", label: "Instagram" },
  { value: "youtube", label: "YouTube" },
  { value: "facebook", label: "Facebook" },
  { value: "other", label: "Other" },
];

const DISCOVERY_CHANNEL_OPTIONS: ChoiceOption<DiscoveryChannel>[] = [
  { value: "social_media", label: "Social media" },
  { value: "search", label: "Search" },
  { value: "friends", label: "Friends" },
  { value: "creators", label: "Creators" },
  { value: "events", label: "Events" },
  { value: "other", label: "Other" },
];

/** API limit (`ICPFields.name`). */
const NAME_MAX_LENGTH = 120;

export type IcpFormState = {
  name: string;
  ageMin: string;
  ageMax: string;
  minorsShare: string;
  genderFemale: string;
  genderMale: string;
  genderOther: string;
  languages: SelectedLanguage[];
  occupations: SelectedIndustry[];
  purchasingPower: PurchasingPower;
  payer: Payer;
  groupTypes: GroupType[];
  motivations: string[];
  painPoints: string[];
  interests: string[];
  platforms: Platform[];
  discoveryChannels: DiscoveryChannel[];
};

type FieldKey = "name" | "ageMin" | "ageMax" | "minorsShare" | "gender";
type FieldErrors = Partial<Record<FieldKey, string>>;

const FIELD_IDS: Record<FieldKey, string> = {
  name: "icp-name",
  ageMin: "icp-age-min",
  ageMax: "icp-age-max",
  minorsShare: "icp-minors-share",
  gender: "icp-gender-female",
};

const FIELD_ORDER: FieldKey[] = [
  "name",
  "ageMin",
  "ageMax",
  "minorsShare",
  "gender",
];

/** Editing any of these state keys makes the field's error stale. */
const FIELD_STATE_KEYS: Record<FieldKey, (keyof IcpFormState)[]> = {
  name: ["name"],
  ageMin: ["ageMin", "ageMax"],
  ageMax: ["ageMin", "ageMax"],
  minorsShare: ["minorsShare"],
  gender: ["genderFemale", "genderMale", "genderOther"],
};

const INITIAL_STATE: IcpFormState = {
  name: "",
  ageMin: "",
  ageMax: "",
  minorsShare: "",
  genderFemale: "",
  genderMale: "",
  genderOther: "",
  languages: [],
  occupations: [],
  purchasingPower: "unknown",
  payer: "unknown",
  groupTypes: [],
  motivations: [],
  painPoints: [],
  interests: [],
  platforms: [],
  discoveryChannels: [],
};

const numberText = (value: number | null | undefined) =>
  value === null || value === undefined ? "" : String(value);

/** Form state for a saved ICP; labels for the pickers come from lookups. */
export function icpToFormState(
  icp: IcpPublic,
  languages: SelectedLanguage[],
  occupations: SelectedIndustry[],
): IcpFormState {
  const split = icp.gender_split ?? {};
  return {
    name: icp.name ?? "",
    ageMin: numberText(icp.age_min),
    ageMax: numberText(icp.age_max),
    minorsShare: numberText(icp.minors_share),
    genderFemale: numberText(split.female),
    genderMale: numberText(split.male),
    genderOther: numberText(split.other),
    languages,
    occupations,
    purchasingPower: icp.purchasing_power ?? "unknown",
    payer: icp.payer ?? "unknown",
    groupTypes: (icp.group_types ?? []).filter((item) => item !== "unknown"),
    motivations: icp.motivations ?? [],
    painPoints: icp.pain_points ?? [],
    interests: icp.interests ?? [],
    platforms: icp.platforms ?? [],
    discoveryChannels: icp.discovery_channels ?? [],
  };
}

function serialize(state: IcpFormState): string {
  return JSON.stringify({
    ...state,
    name: state.name.trim(),
    languages: state.languages.map((item) => item.code),
    occupations: state.occupations.map((item) => item.code),
  });
}

type ParsedNumber = { value: number | null; error?: string };

/** Empty input means "unknown" (null); anything else must be a valid number. */
function parseOptionalNumber(
  raw: string,
  { min, max, integer }: { min: number; max: number; integer: boolean },
): ParsedNumber {
  const text = raw.trim();
  if (text === "") return { value: null };
  const value = Number(text);
  if (!Number.isFinite(value)) return { value: null, error: "Enter a number." };
  if (integer && !Number.isInteger(value)) {
    return { value: null, error: "Enter a whole number." };
  }
  if (value < min || value > max) {
    return { value: null, error: `Enter a value from ${min} to ${max}.` };
  }
  return { value };
}

type BuildResult =
  | { ok: true; payload: Omit<IcpCreate, "organization_id"> }
  | { ok: false; errors: FieldErrors };

function buildPayload(state: IcpFormState): BuildResult {
  const errors: FieldErrors = {};
  const name = state.name.trim();
  if (!name) {
    errors.name = "Give this ICP a short name, e.g. “Weekend party-goers”.";
  } else if (name.length > NAME_MAX_LENGTH) {
    errors.name = `Keep it to ${NAME_MAX_LENGTH} characters or fewer.`;
  }

  const ageMin = parseOptionalNumber(state.ageMin, {
    min: 0,
    max: 120,
    integer: true,
  });
  const ageMax = parseOptionalNumber(state.ageMax, {
    min: 0,
    max: 120,
    integer: true,
  });
  const minorsShare = parseOptionalNumber(state.minorsShare, {
    min: 0,
    max: 100,
    integer: false,
  });
  if (ageMin.error) errors.ageMin = ageMin.error;
  if (ageMax.error) errors.ageMax = ageMax.error;
  if (minorsShare.error) errors.minorsShare = minorsShare.error;
  if (
    !errors.ageMin &&
    !errors.ageMax &&
    ageMin.value !== null &&
    ageMax.value !== null &&
    ageMin.value > ageMax.value
  ) {
    errors.ageMax = "Maximum age can't be lower than the minimum age.";
  }

  const genderEntries = (
    [
      ["female", state.genderFemale],
      ["male", state.genderMale],
      ["other", state.genderOther],
    ] as const
  ).map(([key, raw]) => [
    key,
    parseOptionalNumber(raw, { min: 0, max: 100, integer: false }),
  ] as const);
  const genderError = genderEntries.find(([, parsed]) => parsed.error);
  const genderSplit: Record<string, number> = {};
  for (const [key, parsed] of genderEntries) {
    if (parsed.value !== null) genderSplit[key] = parsed.value;
  }
  const genderTotal = Object.values(genderSplit).reduce(
    (sum, share) => sum + share,
    0,
  );
  if (genderError) {
    errors.gender = `${genderError[0][0].toUpperCase()}${genderError[0].slice(1)}: ${genderError[1].error}`;
  } else if (genderTotal > 100) {
    errors.gender = "The gender split can't add up to more than 100%.";
  }

  if (Object.keys(errors).length > 0) return { ok: false, errors };

  return {
    ok: true,
    payload: {
      name,
      age_min: ageMin.value,
      age_max: ageMax.value,
      minors_share: minorsShare.value,
      gender_split: Object.keys(genderSplit).length > 0 ? genderSplit : null,
      purchasing_power: state.purchasingPower,
      payer: state.payer,
      group_types: state.groupTypes,
      motivations: state.motivations,
      pain_points: state.painPoints,
      interests: state.interests,
      platforms: state.platforms,
      discovery_channels: state.discoveryChannels,
      language_glottocodes: state.languages.map((item) => item.code),
      occupation_codes: state.occupations.map((item) => item.code),
    },
  };
}

type IcpFormProps = {
  organizationName: string;
  initialState?: IcpFormState;
  mode?: "create" | "edit";
  isSaving: boolean;
  submitLabel?: string;
  onSubmit: (payload: Omit<IcpCreate, "organization_id">) => Promise<unknown>;
  onDirtyChange?: (dirty: boolean) => void;
};

export function IcpForm({
  organizationName,
  initialState = INITIAL_STATE,
  mode = "create",
  isSaving,
  submitLabel,
  onSubmit,
  onDirtyChange,
}: IcpFormProps) {
  const [state, setState] = useState<IcpFormState>(initialState);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);

  const baseline = useMemo(() => serialize(initialState), [initialState]);
  const isDirty = serialize(state) !== baseline;
  const isEdit = mode === "edit";

  useEffect(() => {
    onDirtyChange?.(isDirty);
  }, [isDirty, onDirtyChange]);

  const update = (patch: Partial<IcpFormState>) => {
    setState((current) => ({ ...current, ...patch }));
    setFormError(null);
    setErrors((current) => {
      const next = { ...current };
      for (const key of FIELD_ORDER) {
        if (FIELD_STATE_KEYS[key].some((stateKey) => stateKey in patch)) {
          delete next[key];
        }
      }
      return next;
    });
  };

  const handleGenderChange = (
    field: "genderFemale" | "genderMale",
    rawValue: string,
  ) => {
    const counterpart =
      field === "genderFemale" ? "genderMale" : "genderFemale";
    const parsed = parseOptionalNumber(rawValue, {
      min: 0,
      max: 100,
      integer: false,
    });
    if (parsed.value === null || parsed.error) {
      update({ [field]: rawValue });
      return;
    }

    const otherParsed = parseOptionalNumber(state.genderOther, {
      min: 0,
      max: 100,
      integer: false,
    });
    const otherValue =
      otherParsed.value !== null && !otherParsed.error ? otherParsed.value : 0;
    const remaining = Math.max(
      0,
      Math.round((100 - parsed.value - otherValue) * 100) / 100,
    );

    update({
      [field]: rawValue,
      [counterpart]: String(remaining),
    });
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSaving) return;
    setFormError(null);

    const result = buildPayload(state);
    if (!result.ok) {
      setErrors(result.errors);
      const firstInvalid = FIELD_ORDER.find((key) => result.errors[key]);
      if (firstInvalid) {
        document.getElementById(FIELD_IDS[firstInvalid])?.focus();
      }
      return;
    }
    setErrors({});

    try {
      await onSubmit(result.payload);
    } catch (error) {
      setFormError(
        error instanceof ApiError
          ? error.message
          : "Unable to save the ICP. Try again.",
      );
    }
  };

  const numberProps = (key: FieldKey) => ({
    "aria-invalid": errors[key] ? true : undefined,
    "aria-describedby": errors[key] ? `${FIELD_IDS[key]}-error` : undefined,
  });

  return (
    <form
      noValidate
      onSubmit={handleSubmit}
      className="flex flex-col gap-6"
    >
      <p className="text-sm text-ink-secondary">
        Defining the ideal customer for{" "}
        <strong className="font-semibold text-ink">{organizationName}</strong>.
      </p>

      <fieldset
        disabled={isSaving}
        className="m-0 min-w-0 space-y-6 border-0 p-0"
      >
        <Section
          title="Audience"
          description="Who they are, demographically."
        >
          <Field
            label="ICP name"
            htmlFor={FIELD_IDS.name}
          >
            <Input
              id={FIELD_IDS.name}
              maxLength={NAME_MAX_LENGTH}
              placeholder="e.g. Weekend party-goers"
              value={state.name}
              onChange={(event) => update({ name: event.target.value })}
              {...numberProps("name")}
            />
            <FieldError
              id={`${FIELD_IDS.name}-error`}
              message={errors.name}
            />
          </Field>

          <div className="grid gap-5 sm:grid-cols-2">
            <Field
              label="Minimum age"
              htmlFor="icp-age-min"
            >
              <Input
                id="icp-age-min"
                type="number"
                inputMode="numeric"
                min={0}
                max={120}
                step={1}
                placeholder="18"
                value={state.ageMin}
                onChange={(event) => update({ ageMin: event.target.value })}
                {...numberProps("ageMin")}
              />
              <FieldError
                id="icp-age-min-error"
                message={errors.ageMin}
              />
            </Field>

            <Field
              label="Maximum age"
              htmlFor="icp-age-max"
            >
              <Input
                id="icp-age-max"
                type="number"
                inputMode="numeric"
                min={0}
                max={120}
                step={1}
                placeholder="35"
                value={state.ageMax}
                onChange={(event) => update({ ageMax: event.target.value })}
                {...numberProps("ageMax")}
              />
              <FieldError
                id="icp-age-max-error"
                message={errors.ageMax}
              />
            </Field>
          </div>

          <Field
            label="Share of minors (%)"
            htmlFor="icp-minors-share"
          >
            <Input
              id="icp-minors-share"
              type="number"
              inputMode="decimal"
              min={0}
              max={100}
              step="any"
              placeholder="0"
              value={state.minorsShare}
              onChange={(event) => update({ minorsShare: event.target.value })}
              {...numberProps("minorsShare")}
            />
            <FieldError
              id="icp-minors-share-error"
              message={errors.minorsShare}
            />
          </Field>

          <div
            role="group"
            aria-label="Gender split (%)"
            className="space-y-2"
          >
            <p className="text-sm font-medium text-ink-secondary">
              Gender split (%)
            </p>
            <div className="grid grid-cols-3 gap-3">
              <Input
                id="icp-gender-female"
                type="number"
                inputMode="decimal"
                min={0}
                max={100}
                step="any"
                placeholder="Female"
                aria-label="Female share (%)"
                value={state.genderFemale}
                onChange={(event) =>
                  handleGenderChange("genderFemale", event.target.value)
                }
                {...numberProps("gender")}
              />
              <Input
                id="icp-gender-male"
                type="number"
                inputMode="decimal"
                min={0}
                max={100}
                step="any"
                placeholder="Male"
                aria-label="Male share (%)"
                value={state.genderMale}
                onChange={(event) =>
                  handleGenderChange("genderMale", event.target.value)
                }
                {...numberProps("gender")}
              />
              <Input
                id="icp-gender-other"
                type="number"
                inputMode="decimal"
                min={0}
                max={100}
                step="any"
                placeholder="Other"
                aria-label="Other share (%)"
                value={state.genderOther}
                onChange={(event) => update({ genderOther: event.target.value })}
                {...numberProps("gender")}
              />
            </div>
            <FieldError
              id="icp-gender-female-error"
              message={errors.gender}
            />
          </div>

          <Field
            label="Languages they speak"
            htmlFor="icp-languages"
          >
            <LanguageMultiSelect
              id="icp-languages"
              placeholder="Select languages"
              value={state.languages}
              onChange={(languages) => update({ languages })}
            />
          </Field>

          <Field
            label="Industries they work in"
            htmlFor="icp-occupations"
          >
            <IndustryMultiSelect
              id="icp-occupations"
              placeholder="Select industries"
              value={state.occupations}
              onChange={(occupations) => update({ occupations })}
            />
          </Field>
        </Section>

        <Section
          title="Buying behaviour"
          description="How they spend and who they travel with."
        >
          <div className="grid gap-5 sm:grid-cols-2">
            <Field
              label="Purchasing power"
              htmlFor="icp-purchasing-power"
            >
              <CustomSelect
                id="icp-purchasing-power"
                aria-label="Purchasing power"
                options={PURCHASING_POWER_OPTIONS}
                value={state.purchasingPower}
                onChange={(value) =>
                  update({
                    purchasingPower: (value || "unknown") as PurchasingPower,
                  })
                }
              />
            </Field>

            <Field
              label="Who pays"
              htmlFor="icp-payer"
            >
              <CustomSelect
                id="icp-payer"
                aria-label="Who pays"
                options={PAYER_OPTIONS}
                value={state.payer}
                onChange={(value) =>
                  update({ payer: (value || "unknown") as Payer })
                }
              />
            </Field>
          </div>

          <Field
            label="Group types"
            htmlFor="icp-group-types"
          >
            <ChoiceChips
              id="icp-group-types"
              label="Group types"
              options={GROUP_TYPE_OPTIONS}
              value={state.groupTypes}
              onChange={(groupTypes) => update({ groupTypes })}
            />
          </Field>
        </Section>

        <Section
          title="Mindset"
          description="What drives them and what holds them back. Press Enter to add each one."
        >
          <Field
            label="Motivations"
            htmlFor="icp-motivations"
          >
            <TagInput
              id="icp-motivations"
              placeholder="e.g. Meeting new people"
              value={state.motivations}
              onChange={(motivations) => update({ motivations })}
            />
          </Field>

          <Field
            label="Pain points"
            htmlFor="icp-pain-points"
          >
            <TagInput
              id="icp-pain-points"
              placeholder="e.g. Crowded, overpriced beaches"
              value={state.painPoints}
              onChange={(painPoints) => update({ painPoints })}
            />
          </Field>

          <Field
            label="Interests"
            htmlFor="icp-interests"
          >
            <TagInput
              id="icp-interests"
              placeholder="e.g. Nightlife"
              value={state.interests}
              onChange={(interests) => update({ interests })}
            />
          </Field>
        </Section>

        <Section
          title="Where to reach them"
          description="The platforms they use and how they find new places."
        >
          <Field
            label="Platforms"
            htmlFor="icp-platforms"
          >
            <ChoiceChips
              id="icp-platforms"
              label="Platforms"
              options={PLATFORM_OPTIONS}
              value={state.platforms}
              onChange={(platforms) => update({ platforms })}
            />
          </Field>

          <Field
            label="Discovery channels"
            htmlFor="icp-discovery-channels"
          >
            <ChoiceChips
              id="icp-discovery-channels"
              label="Discovery channels"
              options={DISCOVERY_CHANNEL_OPTIONS}
              value={state.discoveryChannels}
              onChange={(discoveryChannels) => update({ discoveryChannels })}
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

      <FormActions
        isEdit={isEdit}
        isDirty={isDirty}
        isSaving={isSaving}
        submitLabel={submitLabel ?? (isEdit ? "Save changes" : "Save ICP")}
        onDiscard={() => {
          setState(initialState);
          setErrors({});
          setFormError(null);
        }}
      />
    </form>
  );
}
