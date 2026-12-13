"use client";

import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { ProductForm } from "@/components/products/product-form";
import { LinkButton, Notice } from "@/components/setup/setup-ui";
import { useCreateProduct, useCurrentOrganization } from "@/hooks/use-products";

export default function AddProductPage() {
  const organization = useCurrentOrganization();
  const { createProduct, product, isSaving, isSaved, reset } =
    useCreateProduct();

  return (
    <main className="material-canvas min-h-dvh p-6 sm:p-10">
      <div className="mx-auto max-w-3xl space-y-8">
        <div className="space-y-3">
          <Link
            href="/dashboard"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-ink-secondary transition-colors hover:text-ink"
          >
            <ArrowLeft
              size={16}
              aria-hidden="true"
            />
            <span>Back to dashboard</span>
          </Link>

          <header className="space-y-2">
            <p className="text-sm font-medium text-brand">Products</p>
            <h1 className="text-3xl font-semibold text-ink">Add a product</h1>
            <p className="text-ink-secondary">
              Create an offer for your organization, including optional event
              dates, venue location, and date-based EUR price tiers.
            </p>
          </header>
        </div>

        {organization.isPending ? (
          <p
            role="status"
            className="text-ink-secondary"
          >
            Loading organization…
          </p>
        ) : organization.isError ? (
          <Notice
            tone="danger"
            title="Set up your organization first"
          >
            <p className="text-sm text-ink-secondary">
              We couldn&apos;t find an active organization for your account.
              Complete the organization setup before adding products.
            </p>
            <LinkButton href="/setup/organization">
              Set up organization
            </LinkButton>
          </Notice>
        ) : isSaved && product ? (
          <Notice
            tone="success"
            title="Product saved"
          >
            <p className="text-sm text-ink-secondary">
              &ldquo;{product.name}&rdquo; (€{product.price}) has been added to{" "}
              <strong className="font-semibold text-ink">
                {organization.data.name}
              </strong>
              .
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <Button
                variant="secondary"
                onClick={reset}
              >
                Add another product
              </Button>
              <LinkButton href="/dashboard">Back to dashboard</LinkButton>
            </div>
          </Notice>
        ) : (
          <ProductForm
            organizationName={organization.data.name}
            isSaving={isSaving}
            onSubmit={createProduct}
          />
        )}
      </div>
    </main>
  );
}
