import type { ErrorResponse } from "@/lib/api/generated/types.gen";

export class ApiError extends Error {
  constructor(
    readonly status: number | undefined,
    readonly payload: ErrorResponse | null,
    cause?: unknown,
  ) {
    super(
      payload?.message ??
        (status
          ? `The API request failed with status ${status}`
          : "The API could not be reached"),
      { cause },
    );
    this.name = "ApiError";
  }
}

export function isErrorResponse(error: unknown): error is ErrorResponse {
  if (!error || typeof error !== "object") {
    return false;
  }

  const candidate = error as Partial<ErrorResponse>;
  return (
    typeof candidate.code === "string" && typeof candidate.message === "string"
  );
}
