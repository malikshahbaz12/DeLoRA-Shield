import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests run against the real API, a job worker and the production build
 * (`vite preview`). All three are started here; locally an already-running API on :8000 is reused,
 * and then a worker must be running beside it too (`make worker`, or `make dev` for both).
 */
const API_URL = process.env.VITE_API_URL ?? "http://127.0.0.1:8000";
// Server mode (auth.spec.ts): the console calls its own origin and `vite preview` forwards /api to
// DELORA_PROXY_API, an API you start yourself (it needs secrets); it is then reused, not started.
const API_HEALTH = `${process.env.DELORA_PROXY_API ?? API_URL}/api/v1/health`;

export default defineConfig({
  testDir: "./e2e",
  snapshotPathTemplate: "{testDir}/__screenshots__/{arg}-{projectName}-{platform}{ext}",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    // E2E_BASE_URL: an installation that is already running (CI: the containers of INSTALL.md). Its
    // certificate comes from its own authority, which this browser does not know.
    baseURL: process.env.E2E_BASE_URL ?? "http://127.0.0.1:4173",
    ignoreHTTPSErrors: process.env.E2E_BASE_URL !== undefined,
    trace: "retain-on-failure",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] }, testIgnore: /perf\.spec\.ts/ },
    {
      // The other engine that people use: the specs that show a reader the way. Pictures, drawings
      // and high contrast are compared in Chromium only.
      name: "firefox",
      use: { ...devices["Desktop Firefox"] },
      testMatch: /(routes|pages|links|frame|keyboard|studio|auth|security)\.spec\.ts/,
    },
    {
      // After all the others: a time measured beside other tests is a time of the laptop, not of
      // the console. On its own: npx playwright test perf.spec.ts --no-deps
      name: "performance",
      use: { ...devices["Desktop Chrome"] },
      testMatch: /perf\.spec\.ts/,
      dependencies: ["chromium", "firefox"],
    },
  ],
  // With DELORA_PROXY_API the servers are already running (server mode needs secrets).
  webServer:
    process.env.DELORA_PROXY_API !== undefined
      ? []
      : [
          {
            // The worker runs lab jobs from the database queue (I-27); it stops with the API.
            command:
              "sh -c 'uv run --frozen python -m delora_worker & W=$!; trap \"kill $W\" EXIT INT TERM; uv run --frozen python -m delora_api'",
            env: { DELORA_LAB_ENABLED: "1" },
            cwd: "..",
            url: API_HEALTH,
            reuseExistingServer: !process.env.CI,
            timeout: 60_000,
          },
          {
            command: "npm run build && npm run preview",
            url: "http://127.0.0.1:4173",
            reuseExistingServer: !process.env.CI,
            timeout: 120_000,
          },
        ],
});
