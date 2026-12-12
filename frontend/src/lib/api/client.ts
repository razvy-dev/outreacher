import { createClient } from "@/lib/api/generated/client";
import { createClientConfig } from "@/lib/api/client-config";
import { ApiError, isErrorResponse } from "@/lib/api/api-error";

// Hooks pass this configured client explicitly to generated query/mutation options.
export const client = createClient(createClientConfig({}));
client.interceptors.error.use((error, response) =>
  error instanceof ApiError
    ? error
    : new ApiError(
        response?.status,
        isErrorResponse(error) ? error : null,
        error,
      ),
);
