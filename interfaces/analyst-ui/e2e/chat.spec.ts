import { test, expect, expandProvenance } from "./fixtures";
import { ask } from "./helpers";

// These tests drive the REAL stack (UI -> API -> orchestrator -> specialists -> gateway ->
// simulators) with the live LLM. Run with the full stack up (`make dev-up`). They implement
// the browser-acceptance items in tests/CLAUDE.md's end-to-end acceptance checklist
// and assert zero console errors / no secrets.

test("initial page is usable and clean", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
  page.on("pageerror", (e) => consoleErrors.push(e.message));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Ask a counterparty credit risk question/i })).toBeVisible();
  expect(consoleErrors, `console errors: ${consoleErrors.join("; ")}`).toHaveLength(0);
});

test("S1 — NSE utilization returns a grounded WARNING answer with provenance", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
  page.on("pageerror", (e) => consoleErrors.push(e.message));
  await page.goto("/");

  const assistant = await ask(page, "What is our Goldman Sachs NSE utilization?");
  await expect(page.locator(".bubble.user").last()).toContainText("Goldman Sachs");
  await expect(assistant.locator(".markdown")).toContainText(/utilization/i, { timeout: 90000 });
  await expect(assistant.locator(".badge-warning")).toHaveText("WARNING");

  const prov = assistant.locator(".provenance");
  // Source system, as-of and data quality are stated in the collapsed header's digest; the tool
  // name lives in the detail, so open the panel before reading it.
  await expect(prov).toContainText("madrisk-credit");
  await expandProvenance(assistant);
  await expect(prov).toContainText("credit_risk.get_nse");
  await expect(prov).toContainText("2026-07-01");
  await expect(prov).toContainText("COMPLETE");

  const bodyText = await page.locator("body").innerText();
  expect(bodyText).not.toMatch(/sk-[A-Za-z0-9_-]{8,}/);
  expect(bodyText).not.toContain("OPENAI_API_KEY");
  expect(consoleErrors, `console errors: ${consoleErrors.join("; ")}`).toHaveLength(0);
});

test("S2 — LimMon hard breach is presented with a BREACH badge", async ({ page }) => {
  await page.goto("/");
  const assistant = await ask(page, "Has Deutsche Bank breached any of its trading limits?");
  await expect(assistant.locator(".markdown")).toContainText(/breach/i, { timeout: 90000 });
  await expect(assistant.locator(".badge-breach")).toHaveText("BREACH");
  await expect(assistant.locator(".markdown")).toContainText(/FX/i);
  await expect(assistant.locator(".provenance")).toContainText("lms");
  // P46: the entity-level limit is clean above a hard-breached product sub-limit. The prose must not
  // report that as an all-clear while the badge says BREACH — the badge alone passing hid this once.
  await expect(assistant.locator(".markdown")).not.toContainText(/\bno breach\b/i);
});

test("cross-domain — NSE + limits for one counterparty is traceable to both sources", async ({
  page,
}) => {
  await page.goto("/");
  const assistant = await ask(
    page,
    "For Goldman Sachs, what is the NSE utilization and are there any limit breaches?",
  );
  await expect(assistant.locator(".markdown")).toContainText(/utilization/i, { timeout: 150000 });
  const prov = assistant.locator(".provenance");
  await expect(prov).toContainText("madrisk-credit");
  await expect(prov).toContainText("lms");
});

test("F2 — an ambiguous entity yields a clarification, not a fabricated figure", async ({ page }) => {
  await page.goto("/");
  const assistant = await ask(page, "How exposed are we to Meridian?");
  await expect(assistant.locator(".markdown")).toContainText(/which/i, { timeout: 90000 });
  await expect(assistant.locator(".markdown")).toContainText(/Meridian Global/i);
  await expect(assistant.locator(".markdown")).toContainText(/Meridian Reserve/i);
  await expect(assistant.locator(".badge-breach")).toHaveCount(0);
});

test("a greeting gets a natural reply, not a refusal", async ({ page }) => {
  await page.goto("/");
  const assistant = await ask(page, "Hi");
  await expect(assistant.locator(".markdown")).toContainText(/help|ask|counterpart/i, {
    timeout: 90000,
  });
  await expect(assistant.locator(".badge-limitation")).toHaveCount(0);
});

test("a 'table of all counterparties' request renders a grounded table", async ({ page }) => {
  await page.goto("/");
  const assistant = await ask(
    page,
    "Give me all counterparties with their utilization percentages as a table",
  );
  await expect(assistant.locator(".markdown table")).toBeVisible({ timeout: 90000 });
  await expect(assistant.locator(".markdown table")).toContainText("Golden State Securities");
  await expandProvenance(assistant);
  await expect(assistant.locator(".provenance")).toContainText(
    "credit_risk.get_utilization_overview",
  );
});

test("New chat resets the conversation", async ({ page }) => {
  await page.goto("/");
  const assistant = await ask(page, "What is the NSE utilization for Deutsche Bank?");
  await expect(assistant.locator(".markdown")).toContainText(/utilization|could not/i, {
    timeout: 90000,
  });
  await page.getByRole("button", { name: /New chat/i }).click();
  await expect(page.getByRole("heading", { name: /Ask a counterparty credit risk question/i })).toBeVisible();
  await expect(page.locator(".bubble")).toHaveCount(0);
  await page.reload();
  await expect(page.locator(".bubble")).toHaveCount(0);
});

test("P86 — the conversation's API cost grows per answer, shows a model breakdown, and resets on New chat", async ({ page }) => {
  await page.goto("/");
  const cost = page.getByRole("button", { name: /API cost/ });
  await expect(cost).toHaveText(/API cost\s+—/);

  const first = await ask(page, "What is the NSE utilization for Goldman Sachs?");
  await expect(first.locator(".markdown")).toContainText(/utilization/i, { timeout: 90000 });
  await expect(cost).toHaveText(/API cost\s+\$\d+\.\d{2,4}\+?/);
  const value = async () => Number((await cost.textContent())!.replace(/[^0-9.]/g, ""));
  const afterOne = await value();
  expect(afterOne).toBeGreaterThan(0);

  await cost.hover();
  const tip = page.getByRole("tooltip");
  await expect(tip).toContainText("including the grounding evaluator");
  await expect(tip.getByRole("listitem").first()).toContainText("$");
  await cost.focus();
  await page.keyboard.press("Escape");
  await expect(tip).toHaveCount(0);

  const second = await ask(page, "And what is its limit status?");
  await expect(second.locator(".markdown")).not.toBeEmpty({ timeout: 90000 });
  await expect.poll(value, { timeout: 90000 }).toBeGreaterThan(afterOne);

  await page.getByRole("button", { name: /New chat/i }).click();
  await expect(cost).toHaveText(/API cost\s+—/);
});
