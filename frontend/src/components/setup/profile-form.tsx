"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Field } from "@/components/inputs/field";
import { Textarea } from "@/components/inputs/input";
import {
  MarketMultiSelect,
  type SelectedMarket,
} from "@/components/inputs/market-multi-select";
import { FormActions } from "@/components/setup/organization-form";
import { FieldError, Section } from "@/components/setup/setup-ui";
import { ApiError } from "@/lib/api/api-error";
import type { OrganizationProfileCreate } from "@/lib/api/generated/types.gen";

/** Product spec: short description is at most 300 characters. */
const DESCRIPTION_MAX_LENGTH = 300;
/** API limit (`OrganizationProfileCreate.positioning`). */
const POSITIONING_MAX_LENGTH = 5000;
/** API limit (`OrganizationProfileCreate.market_ids`). */
const MARKETS_MAX = 100;

type FieldKey = "description" | "positioning" | "markets";

type FieldErrors = Partial<Record<FieldKey, string>>;

const FIELD_IDS: Record<FieldKey, string> = {
  description: "profile-description",
  positioning: "profile-positioning",
  markets: "profile-markets",
};

const FIELD_ORDER: FieldKey[] = ["description", "positioning", "markets"];

export type ProfileFormState = {
  description: string;
  positioning: string;
  markets: SelectedMarket[];
};

const INITIAL_STATE: ProfileFormState = {
  description: "",
  positioning: "",
  markets: [],
};

function buildPayload(
  state: ProfileFormState,
):
  | { ok: true; payload: OrganizationProfileCreate }
  | { ok: false; errors: FieldErrors } {
  const errors: FieldErrors = {};
  const description = state.description.trim();
  const positioning = state.positioning.trim();

  if (!description) {
    errors.description = "Describe the organization in a few words.";
  } else if (description.length > DESCRIPTION_MAX_LENGTH) {
    errors.description = `Keep it to ${DESCRIPTION_MAX_LENGTH} characters or fewer.`;
  }

  if (!positioning) {
    errors.positioning = "Say how you want to be seen on the market.";
  } else if (positioning.length > POSITIONING_MAX_LENGTH) {
    errors.positioning = `Keep it to ${POSITIONING_MAX_LENGTH} characters or fewer.`;
  }

  if (state.markets.length > MARKETS_MAX) {
    errors.markets = `Select up to ${MARKETS_MAX} markets.`;
  }

  if (Object.keys(errors).length > 0) {
    return { ok: false, errors };
  }

  return {
    ok: true,
    payload: {
      description,
      positioning,
      market_ids: state.markets.map((market) => market.code),
    },
  };
}

function serialize(state: ProfileFormState): string {
  return JSON.stringify([
    state.description.trim(),
    state.positioning.trim(),
    state.markets.map((market) => market.code),
  ]);
}

type ProfileFormProps = {
  organizationName: string;
  initialState?: ProfileFormState;
  mode?: "create" | "edit";
  isSaving: boolean;
  onSubmit: (payload: OrganizationProfileCreate) => Promise<unknown>;
  onDirtyChange?: (dirty: boolean) => void;
};

export function ProfileForm({
  organizationName,
  initialState = INITIAL_STATE,
  mode = "create",
  isSaving,
  onSubmit,
  onDirtyChange,
}: ProfileFormProps) {
  const [state, setState] = useState<ProfileFormState>(initialState);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);

  const baseline = useMemo(() => serialize(initialState), [initialState]);
  const isDirty = serialize(state) !== baseline;
  const isEdit = mode === "edit";

  useEffect(() => {
    onDirtyChange?.(isDirty);
  }, [isDirty, onDirtyChange]);

  const update = (key: FieldKey, patch: Partial<ProfileFormState>) => {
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
          : "Unable to save the profile. Try again.",
      );
    }
  };

  const fieldProps = (key: FieldKey) => ({
    "aria-invalid": errors[key] ? true : undefined,
    "aria-describedby": errors[key] ? `${FIELD_IDS[key]}-error` : undefined,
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
          title="About the organization"
          description={`How ${organizationName} describes itself. This is what the campaign copy is written from.`}
        >
          <Field
            label="Short description"
            htmlFor={FIELD_IDS.description}
          >
            <Textarea
              id={FIELD_IDS.description}
              rows={3}
              maxLength={DESCRIPTION_MAX_LENGTH}
              placeholder="What the organization does, in one or two sentences"
              value={state.description}
              onChange={(event) =>
                update("description", { description: event.target.value })
              }
              {...fieldProps("description")}
            />
            <p className="text-xs text-ink-muted">
              {state.description.length}/{DESCRIPTION_MAX_LENGTH}
            </p>
            <FieldError
              id={`${FIELD_IDS.description}-error`}
              message={errors.description}
            />
          </Field>

          <Field
            label="Positioning"
            htmlFor={FIELD_IDS.positioning}
          >
            <Textarea
              id={FIELD_IDS.positioning}
              rows={5}
              maxLength={POSITIONING_MAX_LENGTH}
              placeholder="What makes it different, and who it is for"
              value={state.positioning}
              onChange={(event) =>
                update("positioning", { positioning: event.target.value })
              }
              {...fieldProps("positioning")}
            />
            <FieldError
              id={`${FIELD_IDS.positioning}-error`}
              message={errors.positioning}
            />
          </Field>
        </Section>

        <Section
          title="Markets"
          description="The markets you sell into or want to reach. Optional: you can add them later."
        >
          <Field
            label="Markets"
            htmlFor={FIELD_IDS.markets}
          >
            <MarketMultiSelect
              id={FIELD_IDS.markets}
              placeholder="Select markets"
              value={state.markets}
              onChange={(markets) => update("markets", { markets })}
            />
            <FieldError
              id={`${FIELD_IDS.markets}-error`}
              message={errors.markets}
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
        submitLabel={isEdit ? "Save changes" : "Save profile"}
        onDiscard={() => {
          setState(initialState);
          setErrors({});
          setFormError(null);
        }}
      />
    </form>
  );
}
