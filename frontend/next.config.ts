import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The API exposes list routes with a trailing slash (e.g. /api/v1/countries/).
  // Without this, Next strips the slash and FastAPI redirects back to its own host.
  skipTrailingSlashRedirect: true,
  async rewrites() {
    const apiUrl = process.env.API_URL ?? "http://127.0.0.1:8000";

    return [
      {
        source: "/api/v1/:path*/",
        destination: `${apiUrl}/api/v1/:path*/`,
      },
      {
        source: "/api/v1/:path*",
        destination: `${apiUrl}/api/v1/:path*`,
      },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
