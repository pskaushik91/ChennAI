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
});
