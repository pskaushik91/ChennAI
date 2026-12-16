import type { APIRequestContext } from "@playwright/test";

import { API_BASE_DEFAULT } from "../src/endpoints.generated";
import { test, expect } from "./fixtures";
import { ask, fmtViolations, seriousOrCritical } from "./helpers";

// Agent Canvas: opened from the top bar, eight agents from GET /api/v1/agents, an inspector per
// agent, keyboard-only operation, axe clean in both themes, zero console errors (P80) — and saved
// editing (P81), whose one test writes server-wide state, so it resets the configuration through
// the API before and after itself — as does the revision history (P82). Drives the real stack
// (`make dev-up`). History is append-only and shared, so its checks are relative, never counts.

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

const API = process.env.VITE_API_BASE_URL ?? API_BASE_DEFAULT;

async function resetAgentConfig(request: APIRequestContext) {
  const canvas = await (await request.get(`${API}/api/v1/agents`)).json();
  if (canvas.nodes.some((n: { modified: boolean }) => n.modified)) {
    const r = await request.delete(`${API}/api/v1/agents?expected_revision=${canvas.revision}`);
    expect(r.status()).toBe(200);
  }
}

test.describe("saved editing (P81)", () => {
  test.describe.configure({ mode: "serial" });
  test.beforeEach(async ({ request }) => resetAgentConfig(request));
  test.afterEach(async ({ request }) => resetAgentConfig(request));

  test("edit LimMon's goal, see Edited and the answer chip, then reset", async ({ page }) => {
    test.setTimeout(240_000);
    const consoleErrors = trackConsole(page);
    await page.goto("/");
    await page.getByRole("button", { name: "Agent Canvas" }).click();
    const dialog = page.getByRole("dialog", { name: "Agent Canvas" });
    await dialog.getByRole("button", { name: /^LimMon Limits,/ }).click();
    await dialog.getByRole("tab", { name: "Prompt" }).click();
    const goal = dialog.getByRole("textbox", { name: /Goal/ });
    await goal.press("End");
    await goal.type(" Keep the answer brief.");
    let v = await seriousOrCritical(page);
    expect(v, fmtViolations(v)).toHaveLength(0);

    await dialog.getByRole("button", { name: "Save for everyone" }).click();
    const confirm = page.getByRole("alertdialog");
    await expect(confirm.getByRole("button", { name: "Cancel" })).toBeFocused();
    await confirm.getByRole("button", { name: "Save for everyone" }).click();
    const limmon = dialog.getByRole("button", { name: /^LimMon Limits,.*edited$/ });
    await expect(limmon).toBeVisible();
    await expect(limmon.locator(".canvas-marker")).toHaveText("Edited");
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();

    // `.pending` is the in-flight placeholder, which also carries `.assistant`.
    const answers = page.locator(".bubble.assistant:not(.pending)");
    await ask(page, "Has Deutsche Bank breached any of its trading limits?");
    await expect(answers).toHaveCount(1, { timeout: 150_000 });
    const edited = answers.last();
    await expect(edited.locator(".config-stamp")).toContainText(/Custom agent configuration · rev \d+/,
                                                                 { timeout: 150_000 });

    await page.getByRole("button", { name: "Agent Canvas" }).click();
    await dialog.getByRole("button", { name: /^LimMon Limits,/ }).click();
    await dialog.getByRole("button", { name: "Reset to default" }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Reset for everyone" }).click();
    await expect(dialog.getByRole("button", { name: /^LimMon Limits, Specialist, model [^,]+$/ })).toBeVisible();
    v = await seriousOrCritical(page);
    expect(v, fmtViolations(v)).toHaveLength(0);
    await page.keyboard.press("Escape");

    await ask(page, "Has Deutsche Bank breached any of its trading limits?");
    await expect(answers).toHaveCount(2, { timeout: 150_000 });
    const plain = answers.last();
    await expect(plain.locator(".markdown")).not.toBeEmpty();
    await expect(plain.locator(".config-stamp")).toHaveCount(0);
    expect(consoleErrors, consoleErrors.join("; ")).toHaveLength(0);
  });

  async function saveGoal(request: APIRequestContext, text: string) {
    const canvas = await (await request.get(`${API}/api/v1/agents`)).json();
    const r = await request.put(`${API}/api/v1/agents/limmon`, {
      data: { expected_revision: canvas.revision, override: { prompt: { sections: { goal: text } } } },
    });
    expect(r.status()).toBe(200);
    return (await r.json()).revision as number;
  }

  for (const theme of ["dark", "light"] as const) {
    test(`history — two saves, revert to the first, the node shows it (${theme} theme)`, async ({ page, request }) => {
      const consoleErrors = trackConsole(page);
      const first = await saveGoal(request, "First history edit: list breaches only.");
      const second = await saveGoal(request, "Second history edit: list warnings only.");
      await page.goto("/");
      if (theme === "light") await page.getByRole("button", { name: /switch to light theme/i }).click();
      await page.getByRole("button", { name: "Agent Canvas" }).click();
      const dialog = page.getByRole("dialog", { name: "Agent Canvas" });
      await dialog.getByRole("button", { name: "History" }).click();
      const list = dialog.getByRole("list", { name: "Revisions" });
      const items = list.getByRole("button");
      await expect(items.nth(0)).toHaveText(new RegExp(`^Rev ${second} · .* · Saved · LimMon LimitsCurrent$`));
      await expect(items.nth(1)).toHaveText(new RegExp(`^Rev ${first} · .* · Saved · LimMon Limits$`));

      await items.nth(1).click();
      const changes = dialog.getByRole("region", { name: "LimMon Limits changes" });
      await expect(changes).toContainText("First history edit: list breaches only.");
      await expect(changes).toContainText("Second history edit: list warnings only.");
      const v = await seriousOrCritical(page);
      expect(v, fmtViolations(v)).toHaveLength(0);

      await dialog.getByRole("button", { name: "Revert to this revision" }).click();
      const confirm = page.getByRole("alertdialog", { name: `Revert to revision ${first}?` });
      await expect(confirm.getByRole("button", { name: "Cancel" })).toBeFocused();
      await confirm.getByRole("button", { name: "Revert for everyone" }).click();
      await expect(items.nth(0)).toHaveText(/ · Reverted · LimMon LimitsCurrent$/);

      await dialog.getByRole("button", { name: /^LimMon Limits,.*edited$/ }).click();
      await dialog.getByRole("tab", { name: "Prompt" }).click();
      await expect(dialog.getByRole("textbox", { name: /Goal/ }))
        .toHaveValue("First history edit: list breaches only.");
      expect(consoleErrors, consoleErrors.join("; ")).toHaveLength(0);
    });
  }
});
