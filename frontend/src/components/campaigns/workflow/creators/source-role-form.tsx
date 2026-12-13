"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Input, Select, Textarea } from "@/components/inputs/input";
import {
  CATEGORY_OPTIONS,
  describeActionError,
  type CreatorCategory,
  type RoleField,
} from "@/components/campaigns/workflow/creators/creator-analogs-utils";
import {
  ProvenanceChip,
  provenanceOf,
} from "@/components/campaigns/workflow/creators/source-role-fields";
import { useDecideSourceRole } from "@/hooks/use-creator-analogs";
import type {
  SourceCreatorRolePayload,
  SourceRoleDecision,
} from "@/lib/api/generated/types.gen";

const CATEGORY_VALUES: string[] = CATEGORY_OPTIONS.map((item) => item.value);

const schema = z.object({
  creator_name: z
    .string()
    .trim()
    .min(1, "Enter the creator's name")
    .max(200, "Keep the name under 200 characters"),
  category: z
    .string()
    .refine((value) => CATEGORY_VALUES.includes(value), "Choose a category"),
  campaign_role: z.string().trim().max(500, "Keep it under 500 characters"),
  public_role: z.string().trim().max(300, "Keep it under 300 characters"),
  genre_or_topic: z.string().trim().max(300, "Keep it under 300 characters"),
  audience: z.string().trim().max(300, "Keep it under 300 characters"),
  style: z.string().trim().max(300, "Keep it under 300 characters"),
  note: z.string().trim().max(2000, "Keep the note under 2000 characters"),
});

type RoleFormValues = z.infer<typeof schema>;

type TextField = Exclude<RoleField, "category" | "creator_name">;

const TEXT_FIELDS: { key: TextField; label: string; multiline: boolean }[] = [
  { key: "campaign_role", label: "Role in this campaign", multiline: true },
  { key: "public_role", label: "Public role", multiline: true },
  { key: "genre_or_topic", label: "Genre or topic", multiline: false },
  { key: "audience", label: "Audience", multiline: false },
  { key: "style", label: "Style", multiline: false },
];

function orNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
}

type SourceRoleFormProps = {
  runId: string;
  /** Artifact the user is looking at; null for manual entry with no CA01. */
  artifactId: string | null;
  payload: SourceCreatorRolePayload | null;
  /** Locks the form while a role job is running. */
  disabled: boolean;
  leadText: string;
  onDone: () => void;
  onCancel?: () => void;
  onProposeAgain?: () => void;
};

/** Editable role form. Confirming records the role as stated, not verified. */
export function SourceRoleForm({
  runId,
  artifactId,
  payload,
  disabled,
  leadText,
  onDone,
  onCancel,
  onProposeAgain,
}: SourceRoleFormProps) {
  const decision = useDecideSourceRole(runId);
  const idPrefix = `role-${runId}`;
  const form = useForm<RoleFormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      creator_name: payload?.creator_name ?? "",
      category: payload?.category ?? "",
      campaign_role: payload?.campaign_role ?? "",
      public_role: payload?.public_role ?? "",
      genre_or_topic: payload?.genre_or_topic ?? "",
      audience: payload?.audience ?? "",
      style: payload?.style ?? "",
      note: "",
    },
  });
  const dirty = form.formState.dirtyFields;
  const editedByUser = (Object.keys(dirty) as (keyof RoleFormValues)[]).some(
    (key) => key !== "note" && Boolean(dirty[key]),
  );
  const busy = disabled || decision.isPending;

  function submitConfirm(values: RoleFormValues) {
    const body: SourceRoleDecision = {
      expected_artifact_id: artifactId,
      decision: "confirm",
      creator_name: values.creator_name,
      category: values.category as CreatorCategory,
      campaign_role: orNull(values.campaign_role),
      public_role: orNull(values.public_role),
      genre_or_topic: orNull(values.genre_or_topic),
      audience: orNull(values.audience),
      style: orNull(values.style),
      note: orNull(values.note),
    };
    decision.decide(body, { onSuccess: onDone });
  }

  function submitNoCreator() {
    decision.decide(
      {
        expected_artifact_id: artifactId,
        decision: "no_creator",
        note: orNull(form.getValues("note")),
      },
      { onSuccess: onDone },
    );
  }

  function fieldNote(field: RoleField) {
    const fieldDirty = Boolean(dirty[field]);
    return (
      <span className="flex flex-wrap items-center gap-2">
        <ProvenanceChip
          provenance={fieldDirty ? "user" : provenanceOf(payload, field)}
        />
        {fieldDirty && (
          <span className="text-xs text-ink-muted">
            Edited by you: stored as stated by you, not verified
          </span>
        )}
      </span>
    );
  }

  return (
    <form
      noValidate
      aria-busy={decision.isPending}
      onSubmit={form.handleSubmit(submitConfirm)}
      className="space-y-4"
    >
      <p className="text-sm text-ink-secondary">{leadText}</p>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Field
            label="Creator"
            htmlFor={`${idPrefix}-creator_name`}
          >
            <Input
              id={`${idPrefix}-creator_name`}
              autoComplete="off"
              placeholder="Unknown: no evidence found"
              disabled={busy}
              aria-invalid={
                form.formState.errors.creator_name ? true : undefined
              }
              {...form.register("creator_name")}
            />
          </Field>
          {fieldNote("creator_name")}
        </div>
        <div className="space-y-1.5">
          <Field
            label="Category"
            htmlFor={`${idPrefix}-category`}
          >
            <Select
              id={`${idPrefix}-category`}
              disabled={busy}
              aria-invalid={form.formState.errors.category ? true : undefined}
              {...form.register("category")}
            >
              <option value="">Unknown: choose a category</option>
              {CATEGORY_OPTIONS.map((option) => (
                <option
                  key={option.value}
                  value={option.value}
                >
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
          {fieldNote("category")}
        </div>
        {TEXT_FIELDS.map((item) => (
          <div
            key={item.key}
            className={
              item.multiline ? "space-y-1.5 sm:col-span-2" : "space-y-1.5"
            }
          >
            <Field
              label={item.label}
              htmlFor={`${idPrefix}-${item.key}`}
            >
              {item.multiline ? (
                <Textarea
                  id={`${idPrefix}-${item.key}`}
                  rows={2}
                  placeholder="Unknown: no evidence found"
                  disabled={busy}
                  aria-invalid={
                    form.formState.errors[item.key] ? true : undefined
                  }
                  {...form.register(item.key)}
                />
              ) : (
                <Input
                  id={`${idPrefix}-${item.key}`}
                  autoComplete="off"
                  placeholder="Unknown: no evidence found"
                  disabled={busy}
                  aria-invalid={
                    form.formState.errors[item.key] ? true : undefined
                  }
                  {...form.register(item.key)}
                />
              )}
            </Field>
            {fieldNote(item.key)}
          </div>
        ))}
        <div className="sm:col-span-2">
          <Field
            label="Note (optional)"
            htmlFor={`${idPrefix}-note`}
          >
            <Textarea
              id={`${idPrefix}-note`}
              rows={2}
              disabled={busy}
              {...form.register("note")}
            />
          </Field>
        </div>
      </div>

      {editedByUser && (
        <p className="text-sm text-ink-secondary">
          Your edits are stored as stated by you, not verified.
        </p>
      )}

      {Object.entries(form.formState.errors).map(([name, error]) =>
        error?.message ? (
          <p
            key={name}
            role="alert"
            className="text-sm font-medium text-danger"
          >
            {error.message}
          </p>
        ) : null,
      )}
      {decision.error !== null && (
        <p
          role="alert"
          className="text-sm font-medium text-danger"
        >
          {describeActionError(
            decision.error,
            "The role could not be saved. Try again.",
          )}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button
          type="submit"
          disabled={busy}
        >
          {decision.isPending ? "Saving…" : "Confirm role"}
        </Button>
        <Button
          variant="secondary"
          onClick={submitNoCreator}
          disabled={busy}
        >
          This campaign has no creator
        </Button>
        {onProposeAgain && (
          <Button
            variant="ghost"
            onClick={onProposeAgain}
            disabled={busy}
          >
            Propose again
          </Button>
        )}
        {onCancel && (
          <Button
            variant="ghost"
            onClick={onCancel}
            disabled={decision.isPending}
          >
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}
