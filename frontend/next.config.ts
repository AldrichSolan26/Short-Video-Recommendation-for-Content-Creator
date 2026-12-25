import type { NextConfig } from "next";

// "youtube" plays through the official YouTube IFrame player; "fake" is the local stub used by
// Playwright and offline work (research R-15, R-20). Any other value is a configuration mistake,
// so fail the build or dev server early instead of showing a blank feed.
const PLAYER_DRIVERS = ["youtube", "fake"] as const;
const playerDriver = process.env.NEXT_PUBLIC_PLAYER_DRIVER ?? "youtube";
if (!(PLAYER_DRIVERS as readonly string[]).includes(playerDriver)) {
  throw new Error(
    `NEXT_PUBLIC_PLAYER_DRIVER must be one of ${PLAYER_DRIVERS.join(", ")}; got "${playerDriver}"`,
  );
}

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Builds a self-contained server in .next/standalone for the Docker image (frontend/Dockerfile).
  output: "standalone",
  env: {
    NEXT_PUBLIC_PLAYER_DRIVER: playerDriver,
  },
};

// The Serwist service worker is registered here by wrapping this config (T164).
export default nextConfig;
