"use client";

import { useState } from "react";
import Link from "next/link";
import { zodResolver } from "@hookform/resolvers/zod";
import { Plus, Trash2 } from "lucide-react";
import { useFieldArray, useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/buttons/button";
import { DateInput } from "@/components/inputs/date-input";
import { Field } from "@/components/inputs/field";
import { Input, Textarea } from "@/components/inputs/input";
import { FieldError, Section } from "@/components/setup/setup-ui";
import { ApiError } from "@/lib/api/api-error";
import type {
  ProductCreate,
  ProductPublic,
} from "@/lib/api/generated/types.gen";

const NAME_MAX_LENGTH = 255;
const DECIMAL_PRICE_PATTERN = /^\d{1,10}(\.\d{1,2})?$/;
const ISO_DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

const priceStringSchema = z
  .string()
  .trim()
  .min(1, "Enter a price in EUR.")
  .refine(
    (value) => DECIMAL_PRICE_PATTERN.test(value),
    "Use a non-negative amount with up to 2 decimal places (e.g. 49.99).",
  );

const optionalDateSchema = z
  .string()
  .trim()
  .refine(
    (value) => value === "" || ISO_DATE_PATTERN.test(value),
    "Use YYYY-MM-DD format.",
  );

const priceTierSchema = z
  .object({
    start_date: z
      .string()
      .trim()
      .min(1, "Choose a start date.")
      .refine((value) => ISO_DATE_PATTERN.test(value), "Use YYYY-MM-DD format."),
    end_date: z
      .string()
      .trim()
      .min(1, "Choose an end date.")
      .refine((value) => ISO_DATE_PATTERN.test(value), "Use YYYY-MM-DD format."),
    price: priceStringSchema,
  })
  .refine(
    (tier) => !tier.start_date || !tier.end_date || tier.start_date <= tier.end_date,
    {
      message: "End date must be on or after start date.",
      path: ["end_date"],
    },
  );

const productFormSchema = z
  .object({
    name: z
      .string()
      .trim()
      .min(1, "Enter a product name.")
      .max(
        NAME_MAX_LENGTH,
        `Keep the name to ${NAME_MAX_LENGTH} characters or fewer.`,
      ),
    description: z.string().trim().min(1, "Describe the product."),
    price: priceStringSchema,
    event_start: optionalDateSchema,
    event_end: optionalDateSchema,
    venue: z.string().trim(),
    venue_address: z.string().trim(),
    price_tiers: z.array(priceTierSchema),
  })
  .refine(
    (values) =>
      !values.event_start ||
      !values.event_end ||
      values.event_start <= values.event_end,
    {
      message: "Event end date must be on or after the start date.",
      path: ["event_end"],
    },
  );

export type ProductFormValues = z.infer<typeof productFormSchema>;

const DEFAULT_VALUES: ProductFormValues = {
  name: "",
  description: "",
  price: "",
  event_start: "",
  event_end: "",
  venue: "",
  venue_address: "",
  price_tiers: [],
};

/** Converts a saved product into the string values edited by this form. */
export function productToFormValues(product: ProductPublic): ProductFormValues {
  return {
    name: product.name,
    description: product.description,
    price: product.price,
    event_start: product.event_start ?? "",
    event_end: product.event_end ?? "",
    venue: product.venue ?? "",
    venue_address: product.venue_address ?? "",
    price_tiers: (product.price_tiers ?? []).map((tier) => ({
      start_date: tier.start_date,
      end_date: tier.end_date,
      price: tier.price,
    })),
  };
}

function toProductPayload(values: ProductFormValues): ProductCreate {
  return {
    name: values.name.trim(),
    description: values.description.trim(),
    price: values.price.trim(),
    event_start: values.event_start || null,
    event_end: values.event_end || null,
    venue: values.venue.trim() || null,
    venue_address: values.venue_address.trim() || null,
    price_tiers: values.price_tiers.map((tier) => ({
      start_date: tier.start_date,
      end_date: tier.end_date,
      price: tier.price.trim(),
    })),
  };
}

type ProductFormProps = {
  organizationName: string;
  isSaving: boolean;
  onSubmit: (payload: ProductCreate) => Promise<unknown>;
  mode?: "create" | "edit";
  initialValues?: ProductFormValues;
  cancelHref?: string;
};

export function ProductForm({
  organizationName,
  isSaving,
  onSubmit,
  mode = "create",
  initialValues,
  cancelHref = "/dashboard",
}: ProductFormProps) {
  const [formError, setFormError] = useState<string | null>(null);
  const isEdit = mode === "edit";
  const {
    register,
    control,
    handleSubmit,
    reset,
    formState: { errors, isDirty },
  } = useForm<ProductFormValues>({
    resolver: zodResolver(productFormSchema),
    defaultValues: initialValues ?? DEFAULT_VALUES,
  });

  const { fields, append, remove } = useFieldArray({
    control,
    name: "price_tiers",
  });

  const handleValidSubmit = async (values: ProductFormValues) => {
    if (isSaving) return;
    setFormError(null);

    try {
      await onSubmit(toProductPayload(values));
      if (isEdit) reset(values);
    } catch (error) {
      setFormError(
        error instanceof ApiError
          ? error.message
          : "Unable to save the product. Try again.",
      );
    }
  };

  return (
    <form
      noValidate
      onSubmit={handleSubmit(handleValidSubmit)}
      className="space-y-6"
    >
      <fieldset
        disabled={isSaving}
        className="min-w-0 space-y-6"
      >
        <Section
          title="Product details"
          description={`Core offer details for ${organizationName}. Prices are stored in EUR.`}
        >
          <Field
            label="Product name"
            htmlFor="product-name"
          >
            <Input
              id="product-name"
              maxLength={NAME_MAX_LENGTH}
              placeholder="Summer Music Festival Pass"
              aria-invalid={errors.name ? true : undefined}
              aria-describedby={errors.name ? "product-name-error" : undefined}
              {...register("name")}
            />
            <FieldError
              id="product-name-error"
              message={errors.name?.message}
            />
          </Field>

          <Field
            label="Description"
            htmlFor="product-description"
          >
            <Textarea
              id="product-description"
              rows={4}
              placeholder="What the customer receives, key benefits, and what makes the offer compelling."
              aria-invalid={errors.description ? true : undefined}
              aria-describedby={
                errors.description ? "product-description-error" : undefined
              }
              {...register("description")}
            />
            <FieldError
              id="product-description-error"
              message={errors.description?.message}
            />
          </Field>

          <div className="sm:max-w-xs">
            <Field
              label="Base price (EUR)"
              htmlFor="product-price"
            >
              <Input
                id="product-price"
                type="number"
                step="0.01"
                min="0"
                inputMode="decimal"
                placeholder="49.00"
                aria-invalid={errors.price ? true : undefined}
                aria-describedby={
                  errors.price ? "product-price-error" : undefined
                }
                {...register("price")}
              />
              <FieldError
                id="product-price-error"
                message={errors.price?.message}
              />
            </Field>
          </div>
        </Section>

        <Section
          title="Event & venue details"
          description="Optional. Fill these in if the product is an event or tied to a physical location."
        >
          <div className="grid gap-5 sm:grid-cols-2">
            <Field
              label="Event start date"
              htmlFor="product-event-start"
            >
              <DateInput
                id="product-event-start"
                label=""
                aria-invalid={errors.event_start ? true : undefined}
                aria-describedby={
                  errors.event_start ? "product-event-start-error" : undefined
                }
                {...register("event_start")}
              />
              <FieldError
                id="product-event-start-error"
                message={errors.event_start?.message}
              />
            </Field>

            <Field
              label="Event end date"
              htmlFor="product-event-end"
            >
              <DateInput
                id="product-event-end"
                label=""
                aria-invalid={errors.event_end ? true : undefined}
                aria-describedby={
                  errors.event_end ? "product-event-end-error" : undefined
                }
                {...register("event_end")}
              />
              <FieldError
                id="product-event-end-error"
                message={errors.event_end?.message}
              />
            </Field>
          </div>

          <Field
            label="Venue"
            htmlFor="product-venue"
          >
            <Input
              id="product-venue"
              placeholder="Romexpo Pavilion B"
              aria-invalid={errors.venue ? true : undefined}
              aria-describedby={
                errors.venue ? "product-venue-error" : undefined
              }
              {...register("venue")}
            />
            <FieldError
              id="product-venue-error"
              message={errors.venue?.message}
            />
          </Field>

          <Field
            label="Venue address"
            htmlFor="product-venue-address"
          >
            <Input
              id="product-venue-address"
              placeholder="Bulevardul Mărăști 65-67, București 011465"
              aria-invalid={errors.venue_address ? true : undefined}
              aria-describedby={
                errors.venue_address ? "product-venue-address-error" : undefined
              }
              {...register("venue_address")}
            />
            <FieldError
              id="product-venue-address-error"
              message={errors.venue_address?.message}
            />
          </Field>
        </Section>

        <Section
          title="Price tiers"
          description="Optional. Define date-based pricing windows in EUR (e.g. early bird, regular, last minute)."
        >
          {fields.length === 0 ? (
            <p className="text-sm text-ink-muted">
              No price tiers added yet. The base price will apply by default.
            </p>
          ) : (
            <div className="space-y-4">
              {fields.map((field, index) => {
                const tierErrors = errors.price_tiers?.[index];
                return (
                  <div
                    key={field.id}
                    className="space-y-4 rounded-xl border border-border-subtle p-4"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-sm font-semibold text-ink">
                        Tier {index + 1}
                      </h3>
                      <Button
                        variant="ghost"
                        onClick={() => remove(index)}
                        aria-label={`Remove tier ${index + 1}`}
                      >
                        <Trash2
                          size={16}
                          aria-hidden="true"
                        />
                        <span>Remove</span>
                      </Button>
                    </div>

                    <div className="grid gap-4 sm:grid-cols-3">
                      <Field
                        label="Start date"
                        htmlFor={`tier-start-${index}`}
                      >
                        <DateInput
                          id={`tier-start-${index}`}
                          label=""
                          aria-invalid={
                            tierErrors?.start_date ? true : undefined
                          }
                          aria-describedby={
                            tierErrors?.start_date
                              ? `tier-start-${index}-error`
                              : undefined
                          }
                          {...register(`price_tiers.${index}.start_date`)}
                        />
                        <FieldError
                          id={`tier-start-${index}-error`}
                          message={tierErrors?.start_date?.message}
                        />
                      </Field>

                      <Field
                        label="End date"
                        htmlFor={`tier-end-${index}`}
                      >
                        <DateInput
                          id={`tier-end-${index}`}
                          label=""
                          aria-invalid={tierErrors?.end_date ? true : undefined}
                          aria-describedby={
                            tierErrors?.end_date
                              ? `tier-end-${index}-error`
                              : undefined
                          }
                          {...register(`price_tiers.${index}.end_date`)}
                        />
                        <FieldError
                          id={`tier-end-${index}-error`}
                          message={tierErrors?.end_date?.message}
                        />
                      </Field>

                      <Field
                        label="Price (EUR)"
                        htmlFor={`tier-price-${index}`}
                      >
                        <Input
                          id={`tier-price-${index}`}
                          type="number"
                          step="0.01"
                          min="0"
                          inputMode="decimal"
                          placeholder="39.00"
                          aria-invalid={tierErrors?.price ? true : undefined}
                          aria-describedby={
                            tierErrors?.price
                              ? `tier-price-${index}-error`
                              : undefined
                          }
                          {...register(`price_tiers.${index}.price`)}
                        />
                        <FieldError
                          id={`tier-price-${index}-error`}
                          message={tierErrors?.price?.message}
                        />
                      </Field>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <div>
            <Button
              variant="secondary"
              onClick={() =>
                append({
                  start_date: "",
                  end_date: "",
                  price: "",
                })
              }
            >
              <Plus
                size={16}
                aria-hidden="true"
              />
              <span>Add price tier</span>
            </Button>
          </div>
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

      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="submit"
          disabled={isSaving || (isEdit && !isDirty)}
        >
          {isSaving ? "Saving…" : isEdit ? "Save changes" : "Save product"}
        </Button>
        {isEdit && (
          <Button
            variant="secondary"
            disabled={isSaving || !isDirty}
            onClick={() => reset(initialValues ?? DEFAULT_VALUES)}
          >
            Discard changes
          </Button>
        )}
        <Link
          href={cancelHref}
          className="ui-button ui-button-secondary"
        >
          Cancel
        </Link>
      </div>
    </form>
  );
}
