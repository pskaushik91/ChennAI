import { test, expect, expandProvenance } from "./fixtures";
import { ask, fmtViolations, seriousOrCritical } from "./helpers";

// Phase 4 (WS4): axe accessibility audit across the app's key states. Each audited state must
// have ZERO serious or critical violations. Drives the real stack (`make dev-up`).

// Audit with reduced motion so entrance animations are disabled: this exercises the
// prefers-reduced-motion path AND gives axe stable (non-mid-transition) colors to measure.
test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
});

test("a11y — initial page has no serious/critical violations", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Ask a counterparty credit risk question/i })).toBeVisible();
  const v = await seriousOrCritical(page);
  expect(v, fmtViolations(v)).toHaveLength(0);
});

test("a11y — grounded answer with provenance + severity badges", async ({ page }) => {
  await page.goto("/");
  const assistant = await ask(page, "What is our Goldman Sachs NSE utilization?");
  await expect(assistant.locator(".badge-warning")).toHaveText("WARNING", { timeout: 90000 });
  // Collapsed: the header digest and the audit button carry the panel on their own.
  const collapsed = await seriousOrCritical(page);
  expect(collapsed, fmtViolations(collapsed)).toHaveLength(0);

  // Expanded: the grid and the claim cards are a different set of nodes, so axe has to see both.
  await expandProvenance(assistant);
  const v = await seriousOrCritical(page);
  expect(v, fmtViolations(v)).toHaveLength(0);
});

test("a11y — streaming in progress (aria-live log announces stages)", async ({ page }) => {
  await page.goto("/");
  const main = page.locator("main.conversation");
  await expect(main).toHaveAttribute("aria-live", "polite");
  const input = page.getByRole("textbox", { name: /Message ChennAI/i });
  await input.fill("Is our Goldman Sachs stress exposure within limits?");
  await input.press("Enter");
  await expect(page.locator(".bubble.pending")).toBeVisible();
  const v = await seriousOrCritical(page);
  expect(v, fmtViolations(v)).toHaveLength(0);
});

test("a11y — agent canvas editor with an unsaved draft and the save confirm", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Agent Canvas" }).click();
  const dialog = page.getByRole("dialog", { name: "Agent Canvas" });
  await dialog.getByRole("button", { name: /^LimMon Limits,/ }).click();
  await dialog.getByRole("tab", { name: "Prompt" }).click();
  await dialog.getByRole("textbox", { name: /Goal/ }).press("End");
  await dialog.getByRole("textbox", { name: /Goal/ }).type(" Draft only.");
  await expect(dialog.getByRole("region", { name: "Unsaved changes" })).toBeVisible();
  let v = await seriousOrCritical(page);
  expect(v, fmtViolations(v)).toHaveLength(0);
  // The confirm dialog, then Cancel: nothing is ever saved by this test.
  await dialog.getByRole("button", { name: "Save for everyone" }).click();
  await expect(page.getByRole("alertdialog")).toBeVisible();
  v = await seriousOrCritical(page);
  expect(v, fmtViolations(v)).toHaveLength(0);
  await page.getByRole("alertdialog").getByRole("button", { name: "Cancel" }).click();
});

test("a11y — sidebar with multiple conversations", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /New chat/i }).click();
  await page.getByRole("button", { name: /New chat/i }).click();
  await expect(page.locator(".conversation-item")).toHaveCount(3);
  const v = await seriousOrCritical(page);
  expect(v, fmtViolations(v)).toHaveLength(0);
});

test("a11y — sidebar with the delete confirm open", async ({ page }) => {
  // WS4's zero serious/critical rule covers every interactive state, and a destructive control
  // with a red-on-tint confirm is exactly where contrast tends to slip.
  await page.goto("/");
  await page.getByRole("button", { name: /New chat/i }).click();
  const item = page.locator(".conversation-item.active");
  await item.hover();
  await item.locator(".conversation-delete").click();
  await expect(item.locator(".conversation-confirm-row")).toBeVisible();
  const v = await seriousOrCritical(page);
  expect(v, fmtViolations(v)).toHaveLength(0);
});

test("a11y — sidebar with the clear-all confirmation open", async ({ page }) => {
  // The only global destructive control, and the only modal that is a confirmation — red on a
  // tinted fill inside a dialog, which is where both contrast and dialog labelling tend to slip.
  await page.goto("/");
  await page.getByRole("button", { name: "Clear all chats" }).click();
  await expect(page.getByRole("dialog", { name: "Clear all chats" })).toBeVisible();
  const v = await seriousOrCritical(page);
  expect(v, fmtViolations(v)).toHaveLength(0);
});

test("a11y — clarification / limitation message", async ({ page }) => {
  await page.goto("/");
  const assistant = await ask(page, "How exposed are we to Meridian?");
  await expect(assistant.locator(".markdown")).toContainText(/which|Meridian/i, { timeout: 90000 });
  const v = await seriousOrCritical(page);
  expect(v, fmtViolations(v)).toHaveLength(0);
});
