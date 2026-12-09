import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  // The app is opened on 127.0.0.1 (the backend's CORS origin), not the default localhost.
  allowedDevOrigins: ["127.0.0.1"],
  cacheComponents: true,
  partialPrefetching: true,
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
