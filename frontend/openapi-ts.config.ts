import { defineConfig } from "@hey-api/openapi-ts";

export default defineConfig({
  input:
    process.env.OPENAPI_INPUT ?? "http://127.0.0.1:8000/api/v1/openapi.json",
  output: "src/lib/api/generated",
  plugins: [
    "@hey-api/typescript",
    {
      name: "@hey-api/client-fetch",
      runtimeConfigPath: "./src/lib/api/client-config",
    },
    "@hey-api/sdk",
    {
      name: "zod",
      definitions: true,
      requests: true,
      responses: true,
    },
    {
      name: "@tanstack/react-query",
      queryKeys: {
        tags: true,
      },
    },
  ],
});
