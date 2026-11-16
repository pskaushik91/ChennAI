import type { APIRequestContext, Page } from "@playwright/test";

import { API_BASE_DEFAULT } from "../src/endpoints.generated";
import { test, expect } from "./fixtures";
import { ask, fmtViolations, seriousOrCritical } from "./helpers";

// Agent Canvas settings (P83): switch a specialist off and ask its question, switch the grounding
// evaluator off and ask a grounded one, then Reset all restores both. Server-wide state: it resets
// through the API before and after, and runs in its own Playwright project after every other spec
// (playwright.config.ts) so no parallel spec sees an agent switched off. Drives the real stack.

const API = process.env.VITE_API_BASE_URL ?? API_BASE_DEFAULT;

async function resetAgentConfig(request: APIRequestContext) {
  const canvas = await (await request.get(`${API}/api/v1/agents`)).json();
  if (canvas.nodes.some((n: { modified: boolean }) => n.modified)) {
    const r = await request.delete(`${API}/api/v1/agents?expected_revision=${canvas.revision}`);
    expect(r.status()).toBe(200);
  }
}

function trackConsole(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}

async function switchOff(page: Page, label: string) {
  const dialog = page.getByRole("dialog", { name: "Agent Canvas" });
  await dialog.getByRole("button", { name: new RegExp(`^${label},`) }).click();
  await dialog.getByRole("tab", { name: "Settings" }).click();
  const toggle = dialog.getByRole("switch", { name: "Enabled" });
  await expect(toggle).toHaveAttribute("aria-checked", "true");
  await toggle.click();
  await dialog.getByRole("button", { name: "Save for everyone" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Save for everyone" }).click();
  await expect(dialog.getByRole("button", { name: new RegExp(`^${label},.*switched off`) })).toBeVisible();
}

test.describe("agent settings (P83)", () => {
  test.describe.configure({ mode: "serial" });
  test.beforeEach(async ({ page, request }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await resetAgentConfig(request);
  });
  test.afterEach(async ({ request }) => resetAgentConfig(request));

  for (const theme of ["dark", "light"] as const) {
    test(`switched-off specialist and evaluator, then Reset all (${theme} theme)`, async ({ page }) => {
      test.setTimeout(300_000);
      const consoleErrors = trackConsole(page);
      await page.goto("/");
      if (theme === "light") await page.getByRole("button", { name: /switch to light theme/i }).click();
      const dialog = page.getByRole("dialog", { name: "Agent Canvas" });
      const answers = page.locator(".bubble.assistant:not(.pending)");

      // A switched-off specialist: its question reports the limitation and states no figure.
      await page.getByRole("button", { name: "Agent Canvas" }).click();
      await switchOff(page, "LimMon Limits");
      const card = dialog.getByRole("button", { name: /^LimMon Limits,.*switched off/ });
      await expect(card.getByText("Off", { exact: true })).toBeVisible();
      let v = await seriousOrCritical(page);
      expect(v, fmtViolations(v)).toHaveLength(0);
      await page.keyboard.press("Escape");
      await ask(page, "Has Deutsche Bank breached any of its trading limits?");
      await expect(answers).toHaveCount(1, { timeout: 150_000 });
      const limited = answers.last();
      await expect(limited).toContainText("switched off in the agent configuration");
      await expect(limited.locator(".provenance-digest")).toContainText("No source data");
      expect(await limited.locator(".notice, .markdown").allInnerTexts()).not.toContainEqual(
        expect.stringMatching(/\d+(\.\d+)?\s*%|\$\s*\d/));
      await expect(limited.locator(".config-stamp")).toContainText(/Custom agent configuration · rev \d+/);

      // The evaluator switched off: a grounded answer with no verdict chip, and the stamp says so.
      await page.getByRole("button", { name: "Agent Canvas" }).click();
      await switchOff(page, "Grounding evaluator");
      await page.keyboard.press("Escape");
      await ask(page, "What is our Goldman Sachs NSE utilization?");
      await expect(answers).toHaveCount(2, { timeout: 150_000 });
      const unaudited = answers.last();
      await expect(unaudited.locator(".markdown")).toContainText(/utilization/i, { timeout: 150_000 });
      await expect(unaudited.locator(".config-stamp")).toContainText("grounding check off");
      await expect(unaudited.locator(".provenance-verdict")).toHaveCount(0);

      // Reset all brings both back on.
      await page.getByRole("button", { name: "Agent Canvas" }).click();
      await dialog.getByRole("button", { name: "Reset all" }).click();
      await page.getByRole("alertdialog").getByRole("button", { name: "Reset all for everyone" }).click();
      await expect(dialog.getByRole("button", { name: /switched off/ })).toHaveCount(0);
      await dialog.getByRole("button", { name: /^LimMon Limits,/ }).click();
      await dialog.getByRole("tab", { name: "Settings" }).click();
      await expect(dialog.getByRole("switch", { name: "Enabled" })).toHaveAttribute("aria-checked", "true");
      v = await seriousOrCritical(page);
      expect(v, fmtViolations(v)).toHaveLength(0);
      expect(consoleErrors, consoleErrors.join("; ")).toHaveLength(0);
    });
  }
});
