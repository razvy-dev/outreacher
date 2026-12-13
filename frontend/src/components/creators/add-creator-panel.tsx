"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { AtSign, BadgeCheck, Search } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Input } from "@/components/inputs/input";
import {
  useAddCreator,
  useCreatorPreview,
} from "@/hooks/use-creators";
import { ApiError } from "@/lib/api/api-error";
import type { CreatorSearchResult } from "@/lib/api/generated/types.gen";

const schema = z.object({
  handle: z
    .string()
    .trim()
    .min(1, "Enter a handle")
    .regex(/^@?[A-Za-z0-9._ ]+$/, "Letters, numbers, dots and underscores only"),
});

type FormValues = z.infer<typeof schema>;

const compactCount = new Intl.NumberFormat("en", {
  notation: "compact",
  maximumFractionDigits: 1,
});

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    if (error.status === 422) {
      return "No creator with that handle was found on Instagram or TikTok.";
    }
    return error.message || fallback;
  }
  return fallback;
}

function PreviewRow({ result }: { result: CreatorSearchResult }) {
  return (
    <li className="flex flex-wrap items-center gap-3 rounded-xl border border-border-subtle bg-surface-strong/40 px-3 py-2.5">
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5">
          <p className="truncate text-sm font-semibold text-ink">
            {result.display_name ?? result.username}
          </p>
          {result.is_verified && (
            <BadgeCheck
              size={14}
              aria-label="Verified"
              className="shrink-0 text-brand"
            />
          )}
        </div>
        <p className="truncate text-xs text-ink-secondary">
          @{result.username} · {result.platform}
          {result.followers_count != null &&
            ` · ${compactCount.format(result.followers_count)} followers`}
        </p>
        {result.bio && (
          <p className="mt-1 line-clamp-2 text-xs text-ink-secondary">
            {result.bio}
          </p>
        )}
      </div>
      {result.contact_email && (
        <span className="text-xs font-semibold text-success">
          {result.contact_email}
        </span>
      )}
    </li>
  );
}

type AddCreatorPanelProps = {
  organizationId: string;
  onAdded: () => void;
  onCancel: () => void;
};

/**
 * Two-step add flow: look up a handle on the platforms, review the live
 * profile data, then confirm to save it to the organization.
 */
export function AddCreatorPanel({
  organizationId,
  onAdded,
  onCancel,
}: AddCreatorPanelProps) {
  const preview = useCreatorPreview();
  const add = useAddCreator(organizationId);
  const [previewedHandle, setPreviewedHandle] = useState<string | null>(null);

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { handle: "" },
  });

  const results = preview.result
    ? [...preview.result.instagram, ...preview.result.tiktok]
    : [];

  const onLookup = form.handleSubmit(async (values) => {
    preview.reset();
    add.reset();
    setPreviewedHandle(null);
    try {
      await preview.preview(values.handle);
      setPreviewedHandle(values.handle);
    } catch {
      // surfaced through preview.error
    }
  });

  const onConfirm = async () => {
    if (!previewedHandle) return;
    try {
      await add.addCreator(previewedHandle);
      form.reset();
      preview.reset();
      onAdded();
    } catch {
      // surfaced through add.error
    }
  };

  return (
    <section
      aria-label="Add influencer"
      className="material-glass space-y-4 rounded-2xl border border-border-subtle p-4"
    >
      <form
        noValidate
        onSubmit={onLookup}
        className="flex flex-wrap items-end gap-3"
      >
        <div className="min-w-56 flex-1">
          <Field
            label="Platform handle"
            htmlFor="add-creator-handle"
          >
            <Input
              id="add-creator-handle"
              autoComplete="off"
              placeholder="e.g. eminem or @cristiano"
              {...form.register("handle")}
            />
          </Field>
        </div>
        <div className="flex items-center gap-2">
          <Button
            type="submit"
            variant="secondary"
            disabled={preview.isLoading || add.isAdding}
          >
            <Search
              size={15}
              aria-hidden="true"
            />
            {preview.isLoading ? "Looking up…" : "Look up"}
          </Button>
          <Button
            variant="ghost"
            onClick={onCancel}
            disabled={add.isAdding}
          >
            Cancel
          </Button>
        </div>
      </form>

      {form.formState.errors.handle?.message && (
        <p
          role="alert"
          className="text-sm font-medium text-danger"
        >
          {form.formState.errors.handle.message}
        </p>
      )}
      {preview.error && (
        <p
          role="alert"
          className="text-sm font-medium text-danger"
        >
          {errorMessage(preview.error, "Lookup failed. Try again.")}
        </p>
      )}

      {preview.result && (
        <div className="space-y-3">
          {results.length === 0 ? (
            <p className="text-sm text-ink-secondary">
              <AtSign
                size={14}
                aria-hidden="true"
                className="mr-1 inline"
              />
              No public profile found for that handle on Instagram or TikTok.
              Handles must match exactly.
            </p>
          ) : (
            <>
              <p className="text-sm font-semibold text-ink">
                Found on {results.length} platform
                {results.length > 1 ? "s" : ""} — review before adding:
              </p>
              <ul className="space-y-2">
                {results.map((result) => (
                  <PreviewRow
                    key={`${result.platform}-${result.external_id}`}
                    result={result}
                  />
                ))}
              </ul>
              {add.error && (
                <p
                  role="alert"
                  className="text-sm font-medium text-danger"
                >
                  {errorMessage(add.error, "Could not save. Try again.")}
                </p>
              )}
              <div className="flex items-center gap-2">
                <Button
                  onClick={onConfirm}
                  disabled={add.isAdding}
                >
                  {add.isAdding ? "Adding…" : "Add to influencers"}
                </Button>
                <Button
                  variant="ghost"
                  onClick={() => {
                    preview.reset();
                    setPreviewedHandle(null);
                  }}
                  disabled={add.isAdding}
                >
                  Discard
                </Button>
              </div>
            </>
          )}
        </div>
      )}
    </section>
  );
}
