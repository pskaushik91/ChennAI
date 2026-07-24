import { defineConfig } from "@playwright/test";

// Drives the real running stack (assumes `make dev-up`). No webServer managed here so the
// live LLM path is exercised against the actual API.
export default defineConfig({
  testDir: "./e2e",
  timeout: 180000,
  expect: { timeout: 10000 },
  use: {
    baseURL: process.env.UI_URL ?? "http://localhost:5173",
    headless: true,
  },
  reporter: [["list"]],
});
