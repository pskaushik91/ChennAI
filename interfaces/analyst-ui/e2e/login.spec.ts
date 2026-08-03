// Browser acceptance for the demo sign-in gate (P48).
//
// This file deliberately imports the BASE `test` from @playwright/test, not ./fixtures — the
// fixture seeds the session flag, which is exactly what we need NOT to happen here.
import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const UI = process.env.UI_URL ?? "http://localhost:5173";
const SESSION_KEY = "chennai.session.v1";

test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
});

async function seriousOrCritical(page: any) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  return results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
}

function fmt(violations: any[]): string {
  return violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.length} node(s)`).join("; ");
}

async function signIn(page: any, username: string, password: string) {
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test("the gate is the landing page and the chat is not reachable behind it", async ({ page }) => {
  await page.goto(UI);
  await expect(page.locator(".login-card")).toBeVisible();
  // The chat surface must be genuinely absent, not merely hidden.
  await expect(page.locator(".composer-input")).toHaveCount(0);
  await expect(page.locator(".topbar")).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: /Ask a counterparty credit risk question/i }),
  ).toHaveCount(0);
  // Username is focused so a keyboard user can type straight away.
  await expect(page.getByLabel("Username")).toBeFocused();
});

test("the gate carries the fictional-demo disclaimer and nothing more", async ({ page }) => {
  await page.goto(UI);
  // UI requirement 10 is binding on every screen, including the landing page.
  await expect(page.locator(".login-card .disclaimer")).toContainText(/Fictional demo/i);
  // The explanatory demo-gate note was removed by product decision (P48).
  await expect(page.locator(".login-note")).toHaveCount(0);
});

test("the demo credentials are not displayed on the gate (P48)", async ({ page }) => {
  await page.goto(UI);
  await expect(page.locator(".login-card")).toBeVisible();
  await expect(page.locator(".login-card")).not.toContainText("test / test");
  // Nor pre-filled into the fields.
  await expect(page.getByLabel("Username")).toHaveValue("");
  await expect(page.getByLabel("Password")).toHaveValue("");
});

test("the password field is masked and no secrets appear on the landing page", async ({ page }) => {
  await page.goto(UI);
  await expect(page.locator("#login-password")).toHaveAttribute("type", "password");
  const body = await page.locator("body").innerText();
  expect(body).not.toMatch(/sk-[A-Za-z0-9_-]{8,}/);
  expect(body).not.toContain("OPENAI_API_KEY");
});

test("bad credentials are rejected with an announced error and the chat stays hidden", async ({ page }) => {
  await page.goto(UI);
  await signIn(page, "test", "wrong");
  await expect(page.getByRole("alert")).toContainText(/Incorrect username or password/i);
  await expect(page.locator(".login-card")).toBeVisible();
  await expect(page.locator(".composer-input")).toHaveCount(0);
  // Only the password is cleared, so a typo there doesn't cost the username too.
  await expect(page.getByLabel("Password")).toHaveValue("");
  await expect(page.getByLabel("Username")).toHaveValue("test");
});

test("signing in with the demo credentials, keyboard only, reaches the chat", async ({ page }) => {
  await page.goto(UI);
  // No mouse at all: autofocus lands on Username, Tab reaches Password, Enter submits.
  await page.keyboard.type("test");
  await page.keyboard.press("Tab");
  await page.keyboard.type("test");
  await page.keyboard.press("Enter");

  await expect(
    page.getByRole("heading", { name: /Ask a counterparty credit risk question/i }),
  ).toBeVisible();
  await expect(page.getByRole("textbox", { name: /Message ChennAI/i })).toBeFocused();
  expect(await page.evaluate((k) => sessionStorage.getItem(k), SESSION_KEY)).toBe("1");
});

test("the session is per tab: a reload stays signed in, a new tab shows the gate", async ({ page, context }) => {
  await page.goto(UI);
  await signIn(page, "test", "test");
  await expect(page.getByRole("textbox", { name: /Message ChennAI/i })).toBeVisible();

  await page.reload();
  await expect(page.getByRole("textbox", { name: /Message ChennAI/i })).toBeVisible();
  await expect(page.locator(".login-card")).toHaveCount(0);

  // sessionStorage is per tab, so a second tab in the same context must be gated again.
  const second = await context.newPage();
  await second.goto(UI);
  await expect(second.locator(".login-card")).toBeVisible();
  await second.close();
});

test("Sign out returns to the gate and survives a reload", async ({ page }) => {
  await page.goto(UI);
  await signIn(page, "test", "test");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.locator(".login-card")).toBeVisible();
  await page.reload();
  await expect(page.locator(".login-card")).toBeVisible();
});

test("a11y — the gate has no serious/critical violations (dark)", async ({ page }) => {
  await page.goto(UI);
  await expect(page.locator(".login-card")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  const v = await seriousOrCritical(page);
  expect(v, fmt(v)).toHaveLength(0);
});

test("a11y — the gate has no serious/critical violations (light)", async ({ page }) => {
  // Only possible because theme ownership moved above the gate (P48): the landing page would
  // otherwise carry no data-theme at all.
  await page.addInitScript(() => localStorage.setItem("chennai.theme", "light"));
  await page.goto(UI);
  await expect(page.locator(".login-card")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  const v = await seriousOrCritical(page);
  expect(v, fmt(v)).toHaveLength(0);
});

test("the whole gate flow produces no console errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto(UI);
  await signIn(page, "test", "wrong");
  await expect(page.getByRole("alert")).toBeVisible();
  await signIn(page, "test", "test");
  await expect(page.getByRole("textbox", { name: /Message ChennAI/i })).toBeVisible();
  expect(errors, errors.join(" | ")).toHaveLength(0);
});
