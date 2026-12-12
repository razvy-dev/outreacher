"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/buttons/button";
import { ChoiceChips } from "@/components/inputs/choice-chips";
import { CustomSelect } from "@/components/inputs/custom-select";
import { Field } from "@/components/inputs/field";
import { Input } from "@/components/inputs/input";
import { FieldError } from "@/components/setup/setup-ui";
import { useProducts } from "@/hooks/use-products";
import type { CampaignObjective } from "@/lib/api/generated/types.gen";

const NAME_MAX_LENGTH = 120;

const OBJECTIVE_OPTIONS: { value: CampaignObjective; label: string }[] = [
  { value: "ticket_sales", label: "Ticket sales" },
  { value: "awareness", label: "Awareness" },
  { value: "presale", label: "Presale" },
];

export type CampaignDetailsValues = {
  name: string;
  productId: string;
  objective: CampaignObjective | "";
};

type FieldKey = keyof CampaignDetailsValues;
type FieldErrors = Partial<Record<FieldKey, string>>;

const IDS: Record<FieldKey, string> = {
  name: "campaign-name",
  productId: "campaign-product",
  objective: "campaign-objective",
};

const FIELD_ORDER: FieldKey[] = ["name", "productId", "objective"];

export const EMPTY_DETAILS: CampaignDetailsValues = {
  name: "",
  productId: "",
  objective: "",
};

function validate(values: CampaignDetailsValues): FieldErrors {
  const errors: FieldErrors = {};
  const name = values.name.trim();
  if (!name) {
    errors.name = "Give the campaign a name.";
  } else if (name.length > NAME_MAX_LENGTH) {
    errors.name = `Keep it to ${NAME_MAX_LENGTH} characters or fewer.`;
  }
  if (!values.productId) errors.productId = "Choose the product to promote.";
  if (!values.objective) errors.objective = "Choose the campaign objective.";
  return errors;
}

type CampaignDetailsFormProps = {
  initialValues?: CampaignDetailsValues;
  onSubmit: (values: CampaignDetailsValues) => void;
};

/** Step 1: name, product and objective. Nothing is sent to the API yet. */
export function CampaignDetailsForm({
  initialValues = EMPTY_DETAILS,
  onSubmit,
}: CampaignDetailsFormProps) {
  const products = useProducts();
  const [values, setValues] = useState<CampaignDetailsValues>(initialValues);
  const [errors, setErrors] = useState<FieldErrors>({});

  const update = (patch: Partial<CampaignDetailsValues>) => {
    setValues((current) => ({ ...current, ...patch }));
    setErrors((current) => {
      const next = { ...current };
      for (const key of Object.keys(patch) as FieldKey[]) delete next[key];
      return next;
    });
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const found = validate(values);
    setErrors(found);
    const first = FIELD_ORDER.find((key) => found[key]);
    if (first) {
      document.getElementById(IDS[first])?.focus();
      return;
    }
    onSubmit({ ...values, name: values.name.trim() });
  };

  const errorProps = (key: FieldKey) => ({
    "aria-invalid": errors[key] ? true : undefined,
    "aria-describedby": errors[key] ? `${IDS[key]}-error` : undefined,
  });

  const productList = products.data?.data ?? [];
  const productOptions = productList.map((product) => ({
    value: product.id,
    label: product.name,
  }));
  const hasNoProducts = products.isSuccess && productList.length === 0;

  return (
    <form
      noValidate
      onSubmit={handleSubmit}
      className="material-glass flex flex-col gap-5 rounded-2xl border border-border-subtle p-5 sm:p-6"
    >
      <fieldset className="m-0 min-w-0 space-y-5 border-0 p-0">
        <Field
          label="Campaign name"
          htmlFor={IDS.name}
        >
          <Input
            id={IDS.name}
            maxLength={NAME_MAX_LENGTH}
            placeholder="e.g. Summer launch"
            value={values.name}
            onChange={(event) => update({ name: event.target.value })}
            {...errorProps("name")}
          />
          <FieldError
            id={`${IDS.name}-error`}
            message={errors.name}
          />
        </Field>

        <Field
          label="Product"
          htmlFor={IDS.productId}
        >
          {products.isPending && (
            <p
              role="status"
              className="text-sm text-ink-secondary"
            >
              Loading products…
            </p>
          )}
          {products.isError && (
            <p
              role="alert"
              className="text-sm text-danger"
            >
              Couldn&apos;t load your products. Refresh the page to try again.
            </p>
          )}
          {hasNoProducts && (
            <p className="text-sm text-ink-secondary">
              You have no products yet.{" "}
              <Link
                href="/dashboard/product/add"
                className="font-medium text-brand underline"
              >
                Add a product
              </Link>{" "}
              first, then come back.
            </p>
          )}
          {productOptions.length > 0 && (
            <CustomSelect
              id={IDS.productId}
              options={productOptions}
              placeholder="Choose a product"
              value={values.productId}
              onChange={(productId) => update({ productId })}
              {...errorProps("productId")}
            />
          )}
          <FieldError
            id={`${IDS.productId}-error`}
            message={errors.productId}
          />
        </Field>

        <Field
          label="Objective"
          htmlFor={IDS.objective}
        >
          <ChoiceChips
            id={IDS.objective}
            label="Objective"
            options={OBJECTIVE_OPTIONS}
            value={values.objective ? [values.objective] : []}
            onChange={(selected) =>
              update({ objective: selected[selected.length - 1] ?? "" })
            }
          />
          <FieldError
            id={`${IDS.objective}-error`}
            message={errors.objective}
          />
        </Field>
      </fieldset>

      <Button
        type="submit"
        disabled={hasNoProducts}
        className="self-start"
      >
        Continue
      </Button>
    </form>
  );
}
