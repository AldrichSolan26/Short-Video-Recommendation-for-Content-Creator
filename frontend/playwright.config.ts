import { defineConfig, devices } from "@playwright/test";

// End-to-end tests on two phone profiles (quickstart.md §6.2).
//
//   pnpm exec playwright test                                     every test, fake player
//   NEXT_PUBLIC_PLAYER_DRIVER=youtube pnpm exec playwright test   nightly: @smoke tests only,
//                                                                 real YouTube player
//
// The backend must already be running with seeded demo data (quickstart.md §3 and §6.2).
// Tag a test for the nightly run with: test("...", { tag: "@smoke" }, async ({ page }) => {...})

const playerDriver = process.env.NEXT_PUBLIC_PLAYER_DRIVER ?? "fake";
const realPlayer = playerDriver === "youtube";
const port = 3000; // the backend's CORS_ORIGINS allows http://localhost:3000
const baseURL = `http://localhost:${port}`;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  grep: realPlayer ? /@smoke/ : undefined,

  use: {
    baseURL,
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },

  projects: [
    { name: "mobile-chrome", use: { ...devices["Pixel 7"] } },
    { name: "mobile-safari", use: { ...devices["iPhone 14"] } },
  ],

  webServer: {
    // NEXT_PUBLIC_* values are fixed when the app is built, so the server is built here with
    // the chosen driver rather than only started with it.
    command: "pnpm build && pnpm start",
    url: baseURL,
    env: { NEXT_PUBLIC_PLAYER_DRIVER: playerDriver, PORT: String(port) },
    // Never reuse a server already on port 3000: a `pnpm dev` server may use another player
    // driver, which would make the playback tests fail at random. Stop it before testing.
    reuseExistingServer: false,
    timeout: 300_000,
  },
});
