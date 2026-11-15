import { test, expect } from "./fixtures";
import { fmtViolations, seriousOrCritical } from "./helpers";

// Agent Canvas, Phase 1 (read-only): opened from the top bar, eight agents from GET /api/v1/agents,
// an inspector per agent, keyboard-only operation, axe clean in both themes, zero console errors.
// Drives the real stack (`make dev-up`); no LLM call is made.

test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
});

function trackConsole(page: import("@playwright/test").Page): string[] {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}

test("agent canvas — eight agents, LimMon's tools, zero console errors", async ({ page }) => {
  const consoleErrors = trackConsole(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Agent Canvas" }).click();
  const dialog = page.getByRole("dialog", { name: "Agent Canvas" });
  await expect(dialog).toBeVisible();
  const tree = dialog.getByRole("list", { name: "Agent hierarchy" });
  await expect(tree.getByRole("button")).toHaveCount(8);

  const limmon = tree.getByRole("button", { name: /^LimMon Limits, Specialist, model / });
  await limmon.click();
  await expect(limmon).toHaveAttribute("aria-pressed", "true");
  const inspector = dialog.getByRole("complementary", { name: "LimMon Limits details" });
  await inspector.getByRole("tab", { name: "Tools" }).click();
  await expect(inspector.locator(".canvas-tool-name", { hasText: /^limits\./ }).first()).toBeVisible();
  expect(consoleErrors, consoleErrors.join("; ")).toHaveLength(0);
});

test("agent canvas — keyboard only: open, select, switch tab, Escape returns focus", async ({ page }) => {
  const consoleErrors = trackConsole(page);
  await page.goto("/");
  const trigger = page.getByRole("button", { name: "Agent Canvas" });
  await trigger.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Agent Canvas" });
  await expect(dialog).toBeFocused();

  // Tab to the first node (after the close button), then onward to LimMon, and select it.
  const limmon = dialog.getByRole("button", { name: /^LimMon Limits,/ });
  await page.keyboard.press("Tab"); // close
  for (let i = 0; i < 8 && !(await limmon.evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press("Tab");
  }
  await expect(limmon).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(limmon).toHaveAttribute("aria-pressed", "true");

  const modelTab = dialog.getByRole("tab", { name: "Model" });
  await modelTab.focus();
  await page.keyboard.press("ArrowRight");
  await expect(dialog.getByRole("tab", { name: "Prompt" })).toBeFocused();
  await expect(dialog.getByRole("tab", { name: "Prompt" })).toHaveAttribute("aria-selected", "true");
  await expect(dialog.getByText("Platform guardrails — always applied")).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
  expect(consoleErrors, consoleErrors.join("; ")).toHaveLength(0);
});

for (const theme of ["dark", "light"] as const) {
  test(`a11y — agent canvas open with an inspector (${theme} theme)`, async ({ page }) => {
    await page.goto("/");
    if (theme === "light") await page.getByRole("button", { name: /switch to light theme/i }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    await page.getByRole("button", { name: "Agent Canvas" }).click();
    const dialog = page.getByRole("dialog", { name: "Agent Canvas" });
    await dialog.getByRole("button", { name: /^LimMon Limits,/ }).click();
    for (const tab of ["Model", "Prompt", "Tools", "Settings"]) {
      await dialog.getByRole("tab", { name: tab }).click();
      const v = await seriousOrCritical(page);
      expect(v, `${tab}: ${fmtViolations(v)}`).toHaveLength(0);
    }
    await dialog.getByRole("button", { name: /^Grounding evaluator,/ }).click();
    const v = await seriousOrCritical(page);
    expect(v, fmtViolations(v)).toHaveLength(0);
  });
}
