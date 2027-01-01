import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

const shared: NextConfig = {
  turbopack: {
    root: __dirname,
    rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } },
  },
};

// The build is plain files, served by FastAPI. Only `next dev` has a server, and only that one passes /api on to FastAPI.
export default function config(phase: string): NextConfig {
  if (phase === PHASE_DEVELOPMENT_SERVER) {
    const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8795";
    return { ...shared, devIndicators: false, rewrites: async () => [{ source: "/api/:path*", destination: `${backend}/api/:path*` }] };
  }
  return { ...shared, output: "export" };
}
