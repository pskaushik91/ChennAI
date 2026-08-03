import { test, expect } from "./fixtures";
import AxeBuilder from "@axe-core/playwright";

const UI = process.env.UI_URL ?? "http://localhost:5173";

// Post-Phase-4 UI enhancements: light/dark theme toggle, tool→endpoint mapping in the System
// Architecture overlay, and the new Technical Details overlay. Drives the real UI (make dev-up).

async function seriousOrCritical(page: any) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  return results.violations.filter((v: any) => v.impact === "serious" || v.impact === "critical");
}

test("theme toggle flips light/dark and persists across reload", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
  await page.goto(UI);
  const html = page.locator("html");
  await expect(html).toHaveAttribute("data-theme", "dark");

  await page.getByRole("button", { name: /switch to light theme/i }).click();
  await expect(html).toHaveAttribute("data-theme", "light");

  // Persists across a reload.
  await page.reload();
  await expect(html).toHaveAttribute("data-theme", "light");

  // And toggles back to dark.
  await page.getByRole("button", { name: /switch to dark theme/i }).click();
  await expect(html).toHaveAttribute("data-theme", "dark");
  expect(consoleErrors, consoleErrors.join("; ")).toHaveLength(0);
});

test("a11y — light theme has no serious/critical violations (initial + answered)", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(UI);
  await page.getByRole("button", { name: /switch to light theme/i }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");

  let v = await seriousOrCritical(page);
  expect(v, v.map((x: any) => `${x.id}: ${x.nodes.length}`).join("; ")).toHaveLength(0);

  // A grounded answer with badges + provenance, still in light theme.
  const input = page.getByRole("textbox", { name: /Message ChennAI/i });
  await input.fill("What is our Goldman Sachs NSE utilization?");
  await input.press("Enter");
  await expect(page.locator(".bubble.assistant .badge-warning")).toHaveText("WARNING", { timeout: 90000 });
  v = await seriousOrCritical(page);
  expect(v, v.map((x: any) => `${x.id}: ${x.nodes.length}`).join("; ")).toHaveLength(0);
});

test("a11y — light theme, composer with an ENABLED Send button", async ({ page }) => {
  // Regression guard for a latent contrast bug (P48). Every other light-theme scan happened with
  // the composer empty, so Send was `disabled` — and axe skips disabled controls for contrast. The
  // enabled state put near-white --blue-ink on --blue at 3.48:1, below AA. Hence --blue-solid.
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(UI);
  await page.getByRole("button", { name: /switch to light theme/i }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");

  const send = page.getByRole("button", { name: "Send" });
  await expect(send).toBeDisabled();
  await page.getByRole("textbox", { name: /Message ChennAI/i }).fill("Goldman NSE utilization?");
  await expect(send).toBeEnabled();

  const v = await seriousOrCritical(page);
  expect(v, v.map((x: any) => `${x.id}: ${x.nodes.length}`).join("; ")).toHaveLength(0);
});

test("a11y — light theme has no serious/critical violations across panes/modals", async ({ page }) => {
  // Reduced motion so axe measures settled colors, not mid theme-transition (matches a11y.spec).
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(UI);
  await page.getByRole("button", { name: /switch to light theme/i }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");

  // Model pane + a second conversation in the sidebar.
  await page.getByRole("button", { name: /^Models$/i }).click();
  await page.getByRole("button", { name: /New chat/i }).click();
  let v = await seriousOrCritical(page);
  expect(v, v.map((x: any) => `${x.id}: ${x.nodes.length}`).join("; ")).toHaveLength(0);

  // About ChennAI hub — System Architecture tab in light theme.
  await page.getByRole("button", { name: "About ChennAI" }).click();
  await page.getByRole("tab", { name: "System Architecture" }).click();
  await page.locator('.arch-node[data-block-id="svc-marina"]').hover();
  v = await seriousOrCritical(page);
  expect(v, v.map((x: any) => `${x.id}: ${x.nodes.length}`).join("; ")).toHaveLength(0);

  // Tech Stack tab (axe across the hub tabs), then close the hub.
  await page.getByRole("tab", { name: "Tech Stack" }).click();
  await page.locator('.arch-node[data-block-id="tech-atlatica"]').hover();
  v = await seriousOrCritical(page);
  expect(v, v.map((x: any) => `${x.id}: ${x.nodes.length}`).join("; ")).toHaveLength(0);
  await page.getByRole("button", { name: /Close about ChennAI/i }).click();
  await expect(page.locator(".arch-overlay")).toHaveCount(0);
});

test("System Architecture shows the gateway tool → endpoint mapping per source system", async ({ page }) => {
  await page.goto(UI);
  await page.getByRole("button", { name: "About ChennAI" }).click();
  await page.getByRole("tab", { name: "System Architecture" }).click();
  const modal = page.locator(".arch-modal");
  const detail = modal.locator(".arch-detail");

  // Atlas/Lineage → the single gateway tool it fronts.
  await modal.locator('.arch-node[data-block-id="svc-atlas-lineage"]').hover();
  await expect(detail).toContainText("Gateway tool → endpoint");
  await expect(detail.locator("code", { hasText: "lineage.get_metadata → GET /api/v1/metadata" })).toBeVisible();

  // Marina → a Phase-4 tool mapping.
  await modal.locator('.arch-node[data-block-id="svc-marina"]').hover();
  await expect(detail.locator("code", { hasText: "marina.get_fx_rates → GET /api/v1/fx/rates" })).toBeVisible();
});

test("Technical Details overlay shows the tech-stack flowchart and per-block tech", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
  await page.goto(UI);

  await page.getByRole("button", { name: "About ChennAI" }).click();
  await page.getByRole("tab", { name: "Tech Stack" }).click();
  const modal = page.locator(".arch-overlay[aria-label='About ChennAI'] .arch-modal");
  await expect(modal).toBeVisible();
  await expect(modal.locator(".arch-node-label", { hasText: "Specialist sub-agents ×6" })).toBeVisible();

  const detail = modal.locator(".arch-detail");
  await modal.locator('.arch-node[data-block-id="tech-atlatica"]').hover();
  await expect(detail).toContainText(/knowledge/i);
  await expect(detail.locator("code", { hasText: "libSQL graph store (nodes/edges)" })).toBeVisible();

  await modal.locator('.arch-node[data-block-id="tech-mcp"]').hover();
  await expect(detail.locator("code", { hasText: /Official .mcp. Python SDK/ })).toBeVisible();

  // Closes cleanly.
  await modal.getByRole("button", { name: /Close about ChennAI/i }).click();
  await expect(page.locator(".arch-overlay[aria-label='About ChennAI']")).toHaveCount(0);
  expect(consoleErrors, consoleErrors.join("; ")).toHaveLength(0);
});
