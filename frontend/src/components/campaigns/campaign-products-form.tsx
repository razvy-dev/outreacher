"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/buttons/button";
import { CustomSelect } from "@/components/inputs/custom-select";
import { Field } from "@/components/inputs/field";
import { FieldError } from "@/components/setup/setup-ui";
import { useProducts } from "@/hooks/use-products";

const FIELD_ID = "campaign-products";

export type CampaignProductsValues = {
  productIds: string[];
};

export const EMPTY_PRODUCTS: CampaignProductsValues = {
  productIds: [],
};

type CampaignProductsFormProps = {
  initialValues?: CampaignProductsValues;
  onSubmit: (values: CampaignProductsValues) => void;
  onBack: () => void;
};

/** Step 2: the organization products sold through this campaign. */
export function CampaignProductsForm({
  initialValues = EMPTY_PRODUCTS,
  onSubmit,
  onBack,
}: CampaignProductsFormProps) {
  const products = useProducts();
  const [productIds, setProductIds] = useState<string[]>(
    initialValues.productIds,
  );
  const [error, setError] = useState<string | null>(null);

  const productList = products.data?.data ?? [];
  const productOptions = productList.map((product) => ({
    value: product.id,
    label: product.name,
  }));
  const hasNoProducts = products.isSuccess && productList.length === 0;

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (productIds.length === 0) {
      setError("Choose at least one product sold in this campaign.");
      document.getElementById(FIELD_ID)?.focus();
      return;
    }
    onSubmit({ productIds });
  };

  return (
    <form
      noValidate
      onSubmit={handleSubmit}
      className="material-glass flex flex-col gap-5 rounded-2xl border border-border-subtle p-5 sm:p-6"
    >
      <fieldset className="m-0 min-w-0 space-y-5 border-0 p-0">
        <Field
          label="Products in this campaign"
          htmlFor={FIELD_ID}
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
              id={FIELD_ID}
              multiple
              options={productOptions}
              placeholder="Choose one or more products"
              value={productIds}
              onChange={(selected) => {
                setProductIds(selected);
                setError(null);
              }}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? `${FIELD_ID}-error` : undefined}
            />
          )}
          <FieldError
            id={`${FIELD_ID}-error`}
            message={error ?? undefined}
          />
        </Field>
        <p className="text-sm text-ink-secondary">
          These products are linked to the campaign itself, so changing them
          later does not rewrite the original campaign input history.
        </p>
      </fieldset>

      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant="ghost"
          onClick={onBack}
        >
          Back
        </Button>
        <Button
          type="submit"
          disabled={hasNoProducts}
        >
          Continue
        </Button>
      </div>
    </form>
  );
}
