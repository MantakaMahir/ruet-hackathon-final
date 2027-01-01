import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

// The build is plain files, served by FastAPI. Only `next dev` has a server, and only that one passes /api on to FastAPI.
export default function config(phase: string): NextConfig {
  if (phase === PHASE_DEVELOPMENT_SERVER) {
    const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8795";
    return {
      turbopack: { root: __dirname },
      rewrites: async () => [{ source: "/api/:path*", destination: `${backend}/api/:path*` }],
    };
  }
  return { output: "export", turbopack: { root: __dirname } };
}
