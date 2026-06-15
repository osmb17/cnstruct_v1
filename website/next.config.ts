import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Pin the workspace root to this folder. The repo has lockfiles in several
  // places (desktop/, the home dir), and Next would otherwise guess wrong.
  turbopack: {
    root: import.meta.dirname,
  },
};

export default nextConfig;
