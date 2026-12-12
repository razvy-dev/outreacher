import type { CreateClientConfig } from "@/lib/api/generated/client.gen";

export const createClientConfig: CreateClientConfig = (config) => ({
  ...config,
  baseUrl:
    typeof window === "undefined"
      ? (process.env.API_URL ?? "http://127.0.0.1:8000")
      : window.location.origin,
  credentials: "include",
});
