"use client";

import Link from "next/link";
import {
  ArrowLeft,
  CalendarDays,
  CircleDollarSign,
  Layers,
  MapPin,
  type LucideIcon,
} from "lucide-react";
import {
  ProductForm,
  productToFormValues,
} from "@/components/products/product-form";
import {
  LoadError,
  SettingsSkeleton,
  StatusBanner,
  useSavedFlash,
} from "@/components/settings/settings-ui";
import {
  useCurrentOrganization,
  useProduct,
  useUpdateProduct,
} from "@/hooks/use-products";
import { ApiError } from "@/lib/api/api-error";
import type {
  ProductCreate,
  ProductPublic,
} from "@/lib/api/generated/types.gen";

function BackToDashboard() {
  return (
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
  );
}

function LoadingState() {
  return (
    <div className="mx-auto w-full max-w-4xl space-y-6">
      <BackToDashboard />
      <SettingsSkeleton rows={3} />
    </div>
  );
}

function SummaryRow({
  icon: Icon,
  label,
  value,
}: {
  icon: LucideIcon;
  label: string;
  value: string;
}) {
  return (
    <div className="flex items-start gap-3 rounded-xl bg-surface/60 p-3">
      <Icon
        size={17}
        aria-hidden="true"
        className="mt-0.5 shrink-0 text-brand"
      />
      <div className="min-w-0">
        <p className="text-xs font-medium uppercase tracking-[0.12em] text-ink-muted">
          {label}
        </p>
        <p className="mt-1 break-words text-sm font-semibold text-ink">
          {value}
        </p>
      </div>
    </div>
  );
}

function eventSummary(product: ProductPublic) {
  if (product.event_start && product.event_end) {
    return product.event_start === product.event_end
      ? product.event_start
      : `${product.event_start} → ${product.event_end}`;
  }
  if (product.event_start) return `Starts ${product.event_start}`;
  if (product.event_end) return `Ends ${product.event_end}`;
  return "No event dates";
}

function venueSummary(product: ProductPublic) {
  const venue = product.venue?.trim();
  const address = product.venue_address?.trim();
  if (venue && address) return `${venue}, ${address}`;
  return venue || address || "No venue details";
}

function tierSummary(product: ProductPublic) {
  const count = product.price_tiers?.length ?? 0;
  if (count === 0) return "Base price only";
  return `${count} date-based ${count === 1 ? "tier" : "tiers"}`;
}

function ProductSummary({ product }: { product: ProductPublic }) {
  return (
    <aside className="space-y-4 xl:sticky xl:top-24">
      <section className="material-glass space-y-4 rounded-2xl border border-border-subtle p-5">
        <header className="space-y-1">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-brand">
            Offer snapshot
          </p>
          <h2 className="text-lg font-semibold text-ink">Reusable context</h2>
        </header>
        <div className="space-y-3">
          <SummaryRow
            icon={CircleDollarSign}
            label="Base price"
            value={`€${product.price}`}
          />
          <SummaryRow
            icon={CalendarDays}
            label="Event window"
            value={eventSummary(product)}
          />
          <SummaryRow
            icon={MapPin}
            label="Venue"
            value={venueSummary(product)}
          />
          <SummaryRow
            icon={Layers}
            label="Price tiers"
            value={tierSummary(product)}
          />
        </div>
      </section>

      <section className="material-glass space-y-2 rounded-2xl border border-border-subtle p-5">
        <h2 className="text-sm font-semibold text-ink">How this is used</h2>
        <p className="text-sm leading-6 text-ink-secondary">
          Campaigns select this product as reusable offer context. Review the
          description, event window and price tiers before generating localized
          copy.
        </p>
      </section>
    </aside>
  );
}

export function ProductEdit({ productId }: { productId: string }) {
  const organization = useCurrentOrganization();
  const productQuery = useProduct(productId);
  const { updateProduct, isSaving } = useUpdateProduct();
  const savedFlash = useSavedFlash();

  if (organization.isPending || productQuery.isPending) {
    return <LoadingState />;
  }

  if (organization.isError) {
    return (
      <div className="mx-auto w-full max-w-4xl space-y-6">
        <BackToDashboard />
        <LoadError
          what="your organization"
          onRetry={() => organization.refetch()}
        />
      </div>
    );
  }

  if (productQuery.isError || !productQuery.data) {
    const unavailable =
      productQuery.error instanceof ApiError &&
      (productQuery.error.status === 404 || productQuery.error.status === 422);
    return (
      <div className="mx-auto w-full max-w-4xl space-y-6">
        <BackToDashboard />
        {unavailable ? (
          <StatusBanner tone="danger">
            <p className="font-semibold text-ink">Product not found</p>
            <p>This product may have been deleted, or the link is invalid.</p>
          </StatusBanner>
        ) : (
          <LoadError
            what="this product"
            onRetry={() => productQuery.refetch()}
          />
        )}
      </div>
    );
  }

  const product = productQuery.data;

  const saveProduct = async (payload: ProductCreate) => {
    savedFlash.clear();
    await updateProduct(product.id, payload);
    savedFlash.flash("Product changes saved.");
  };

  return (
    <div className="mx-auto w-full max-w-6xl space-y-6">
      <div className="space-y-4">
        <BackToDashboard />
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div className="min-w-0 space-y-2">
            <p className="text-sm font-medium text-brand">Product editor</p>
            <h1 className="max-w-3xl break-words text-3xl font-semibold text-ink sm:text-4xl">
              {product.name}
            </h1>
            <p className="max-w-2xl text-sm text-ink-secondary sm:text-base">
              Update this offer for {organization.data.name}. Saved changes are
              available to future campaign work.
            </p>
          </div>
          <div className="material-glass rounded-2xl border border-border-subtle px-4 py-3">
            <p className="text-xs font-medium uppercase tracking-[0.12em] text-ink-muted">
              Base price
            </p>
            <p
              data-numeric
              className="mt-1 text-2xl font-semibold text-ink"
            >
              €{product.price}
            </p>
          </div>
        </header>
      </div>

      {savedFlash.message && (
        <StatusBanner tone="success">
          <p className="font-semibold text-ink">{savedFlash.message}</p>
          <p>The latest values are now available to future campaign work.</p>
        </StatusBanner>
      )}

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <ProductForm
          mode="edit"
          organizationName={organization.data.name}
          isSaving={isSaving}
          initialValues={productToFormValues(product)}
          onSubmit={saveProduct}
        />
        <ProductSummary product={product} />
      </div>
    </div>
  );
}
