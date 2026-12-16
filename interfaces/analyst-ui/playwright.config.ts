import { defineConfig } from "@playwright/test";

import { UI_ORIGIN } from "./src/endpoints.generated";

// Drives the real running stack (assumes `make dev-up`). No webServer managed here so the
// live LLM path is exercised against the actual API.
export default defineConfig({
  testDir: "./e2e",
  timeout: 180000,
  expect: { timeout: 10000 },
  use: {
    // Specs navigate with page.goto("/"); the origin is config/services.toml via `make gen` (P66).
    baseURL: process.env.UI_URL ?? UI_ORIGIN,
    headless: true,
  },
  reporter: [["list"]],
  // Switching an agent off (P83) changes every user's answers, so that spec runs only after
  // every other spec has finished — it would otherwise remove the verdicts and the LimMon answers
  // the parallel specs assert on. `npx playwright test` runs both projects, in that order; to run
  // that spec alone: `npx playwright test e2e/agent-settings.spec.ts --project=agent-settings --no-deps`.
  projects: [
    { name: "main", testIgnore: /agent-settings\.spec\.ts/ },
    { name: "agent-settings", testMatch: /agent-settings\.spec\.ts/, dependencies: ["main"] },
  ],
});
