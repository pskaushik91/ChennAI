import { test, expect, expandProvenance } from "./fixtures";
import AxeBuilder from "@axe-core/playwright";

const UI = process.env.UI_URL ?? "http://localhost:5173";

// Phase 4 (WS4): axe accessibility audit across the app's key states. Each audited state must
// have ZERO serious or critical violations. Drives the real stack (`make dev-up`).

// Audit with reduced motion so entrance animations are disabled: this exercises the
// prefers-reduced-motion path AND gives axe stable (non-mid-transition) colors to measure.
test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
});

async function ask(page: any, text: string) {
  const input = page.getByRole("textbox", { name: /Message ChennAI/i });
  await input.fill(text);
  await input.press("Enter");
  return page.locator(".bubble.assistant").last();
}

async function seriousOrCritical(page: any) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  return results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
}

function fmt(violations: any[]): string {
  return violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.length} node(s)`).join("; ");
}

test("a11y — initial page has no serious/critical violations", async ({ page }) => {
  await page.goto(UI);
  await expect(page.getByRole("heading", { name: /Ask a counterparty credit risk question/i })).toBeVisible();
  const v = await seriousOrCritical(page);
  expect(v, fmt(v)).toHaveLength(0);
});

test("a11y — grounded answer with provenance + severity badges", async ({ page }) => {
  await page.goto(UI);
  const assistant = await ask(page, "What is our Goldman Sachs NSE utilization?");
  await expect(assistant.locator(".badge-warning")).toHaveText("WARNING", { timeout: 90000 });
  // Collapsed: the header digest and the audit button carry the panel on their own.
  const collapsed = await seriousOrCritical(page);
  expect(collapsed, fmt(collapsed)).toHaveLength(0);

  // Expanded: the grid and the claim cards are a different set of nodes, so axe has to see both.
  await expandProvenance(assistant);
  const v = await seriousOrCritical(page);
  expect(v, fmt(v)).toHaveLength(0);
});

test("a11y — streaming in progress (aria-live log announces stages)", async ({ page }) => {
  await page.goto(UI);
  const main = page.locator("main.conversation");
  await expect(main).toHaveAttribute("aria-live", "polite");
  const input = page.getByRole("textbox", { name: /Message ChennAI/i });
  await input.fill("Is our Goldman Sachs stress exposure within limits?");
  await input.press("Enter");
  await expect(page.locator(".bubble.pending")).toBeVisible();
  const v = await seriousOrCritical(page);
  expect(v, fmt(v)).toHaveLength(0);
});

test("a11y — model pane open", async ({ page }) => {
  await page.goto(UI);
  await page.getByRole("button", { name: /^Models$/i }).click();
  await expect(page.getByRole("dialog", { name: /Model selection/i })).toBeVisible();
  const v = await seriousOrCritical(page);
  expect(v, fmt(v)).toHaveLength(0);
});

test("a11y — sidebar with multiple conversations", async ({ page }) => {
  await page.goto(UI);
  await page.getByRole("button", { name: /New chat/i }).click();
  await page.getByRole("button", { name: /New chat/i }).click();
  await expect(page.locator(".conversation-item")).toHaveCount(3);
  const v = await seriousOrCritical(page);
  expect(v, fmt(v)).toHaveLength(0);
});

test("a11y — sidebar with the delete confirm open", async ({ page }) => {
  // WS4's zero serious/critical rule covers every interactive state, and a destructive control
  // with a red-on-tint confirm is exactly where contrast tends to slip.
  await page.goto(UI);
  await page.getByRole("button", { name: /New chat/i }).click();
  const item = page.locator(".conversation-item.active");
  await item.hover();
  await item.locator(".conversation-delete").click();
  await expect(item.locator(".conversation-confirm-row")).toBeVisible();
  const v = await seriousOrCritical(page);
  expect(v, fmt(v)).toHaveLength(0);
});

test("a11y — sidebar with the clear-all confirmation open", async ({ page }) => {
  // The only global destructive control, and the only modal that is a confirmation — red on a
  // tinted fill inside a dialog, which is where both contrast and dialog labelling tend to slip.
  await page.goto(UI);
  await page.getByRole("button", { name: "Clear all chats" }).click();
  await expect(page.getByRole("dialog", { name: "Clear all chats" })).toBeVisible();
  const v = await seriousOrCritical(page);
  expect(v, fmt(v)).toHaveLength(0);
});

test("a11y — clarification / limitation message", async ({ page }) => {
  await page.goto(UI);
  const assistant = await ask(page, "How exposed are we to Meridian?");
  await expect(assistant.locator(".markdown")).toContainText(/which|Meridian/i, { timeout: 90000 });
  const v = await seriousOrCritical(page);
  expect(v, fmt(v)).toHaveLength(0);
});
