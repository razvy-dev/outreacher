"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Input, Textarea } from "@/components/inputs/input";
import type { CreatorPublic } from "@/lib/api/generated/types.gen";

const schema = z.object({
  display_name: z.string().trim().max(255, "Keep it under 255 characters"),
  bio: z.string().trim().max(2000, "Keep it under 2000 characters"),
  external_url: z
    .string()
    .trim()
    .refine(
      (value) => value === "" || /^https?:\/\/.+/.test(value),
      "Must start with http:// or https://",
    ),
  contact_email: z
    .string()
    .trim()
    .refine(
      (value) => value === "" || z.string().email().safeParse(value).success,
      "Enter a valid email address",
    ),
  contact_phone: z.string().trim().max(64, "Keep it under 64 characters"),
});

export type CreatorEditValues = z.infer<typeof schema>;

type CreatorEditFormProps = {
  creator: CreatorPublic;
  isSaving: boolean;
  serverError: string | null;
  onSave: (values: CreatorEditValues) => void;
  onCancel: () => void;
};

/** Inline editor for the manually curated creator fields. */
export function CreatorEditForm({
  creator,
  isSaving,
  serverError,
  onSave,
  onCancel,
}: CreatorEditFormProps) {
  const form = useForm<CreatorEditValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      display_name: creator.display_name ?? "",
      bio: creator.bio ?? "",
      external_url: creator.external_url ?? "",
      contact_email: creator.contact_email ?? "",
      contact_phone: creator.contact_phone ?? "",
    },
  });

  return (
    <form
      noValidate
      aria-busy={form.formState.isSubmitting}
      onSubmit={form.handleSubmit((values) =>
        onSave({
          display_name: values.display_name,
          bio: values.bio,
          external_url: values.external_url,
          contact_email: values.contact_email,
          contact_phone: values.contact_phone,
        }),
      )}
      className="grid gap-4 sm:grid-cols-2"
    >
      <Field
        label="Display name"
        htmlFor={`edit-display-name-${creator.id}`}
      >
        <Input
          id={`edit-display-name-${creator.id}`}
          autoComplete="off"
          {...form.register("display_name")}
        />
      </Field>
      <Field
        label="Contact email"
        htmlFor={`edit-contact-email-${creator.id}`}
      >
        <Input
          id={`edit-contact-email-${creator.id}`}
          type="email"
          autoComplete="off"
          placeholder="Published business email"
          {...form.register("contact_email")}
        />
      </Field>
      <Field
        label="Contact phone"
        htmlFor={`edit-contact-phone-${creator.id}`}
      >
        <Input
          id={`edit-contact-phone-${creator.id}`}
          autoComplete="off"
          {...form.register("contact_phone")}
        />
      </Field>
      <Field
        label="External URL"
        htmlFor={`edit-external-url-${creator.id}`}
      >
        <Input
          id={`edit-external-url-${creator.id}`}
          type="url"
          autoComplete="off"
          placeholder="https://…"
          {...form.register("external_url")}
        />
      </Field>
      <div className="sm:col-span-2">
        <Field
          label="Bio"
          htmlFor={`edit-bio-${creator.id}`}
        >
          <Textarea
            id={`edit-bio-${creator.id}`}
            rows={3}
            {...form.register("bio")}
          />
        </Field>
      </div>

      {serverError && (
        <p
          role="alert"
          className="text-sm font-medium text-danger sm:col-span-2"
        >
          {serverError}
        </p>
      )}
      {Object.values(form.formState.errors).map(
        (error, index) =>
          error?.message && (
            <p
              key={index}
              role="alert"
              className="text-sm font-medium text-danger sm:col-span-2"
            >
              {error.message}
            </p>
          ),
      )}

      <div className="flex items-center gap-2 sm:col-span-2">
        <Button
          type="submit"
          disabled={isSaving || form.formState.isSubmitting}
        >
          {isSaving ? "Saving…" : "Save changes"}
        </Button>
        <Button
          variant="ghost"
          onClick={onCancel}
          disabled={isSaving}
        >
          Cancel
        </Button>
      </div>
    </form>
  );
}
