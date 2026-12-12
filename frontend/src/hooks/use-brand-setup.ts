"use client";

import { useMutation } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { brandsCreateBrandMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { BrandPublic } from "@/lib/api/generated/types.gen";

/** JSON part of the multipart brand request (`brand` form field). */
export type BrandPayload = Pick<
  BrandPublic,
  "voice" | "slang_level" | "colors" | "fonts" | "visual_style"
> & {
  organization_id?: string | null;
};

export type BrandSubmission = {
  brand: BrandPayload;
  logoFiles: File[];
  fontFiles: File[];
  brandGuideFile: File | null;
};

/**
 * Saves the brand (POST /brands/, multipart).
 *
 * The API reads the brand fields from one JSON form field and the uploads as
 * separate file parts. `saveBrand` resolves with the created brand and rejects
 * with an `ApiError` (409 `brand_already_exists` when one is already saved).
 */
export function useSaveBrand() {
  const mutation = useMutation({
    ...brandsCreateBrandMutation({ client }),
    retry: false,
  });

  return {
    saveBrand: ({
      brand,
      logoFiles,
      fontFiles,
      brandGuideFile,
    }: BrandSubmission) =>
      mutation.mutateAsync({
        body: {
          brand: JSON.stringify(brand),
          logo_files: logoFiles,
          font_files: fontFiles,
          brand_guide_file: brandGuideFile,
        },
      }),
    brand: mutation.data ?? null,
    error: mutation.error,
    isSaving: mutation.isPending,
    isSaved: mutation.isSuccess,
    reset: mutation.reset,
  };
}
