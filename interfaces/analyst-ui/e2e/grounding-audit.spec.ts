import { test, expect, expandProvenance } from "./fixtures";
import AxeBuilder from "@axe-core/playwright";

const UI = process.env.UI_URL ?? "http://localhost:5173";

// The grounding audit (P58), driven against the REAL stack with the live LLM. Run with the full
// stack up (`make dev-up`) and OPENAI_MODEL set. Asserts that what the popup shows is the
// system's own record of the turn — and that it shows no tool results, model names, or secrets.

async function ask(page: any, text: string) {
  const input = page.getByRole("textbox", { name: /Message ChennAI/i });
  await input.fill(text);
  await input.press("Enter");
  return page.locator(".bubble.assistant").last();
}

test("the audit lists the agents and tool calls behind a grounded answer", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
  page.on("pageerror", (e) => consoleErrors.push(e.message));
  await page.goto(UI);

  const assistant = await ask(page, "What is our Goldman Sachs NSE utilization?");
  await expect(assistant.locator(".markdown")).toContainText(/utilization/i, { timeout: 90000 });

  // The inline provenance block is still there and still names its grounding (UI requirement 4):
  // collapsed it shows the digest, and one click brings back the full detail.
  await expect(assistant.locator(".provenance-digest")).toContainText("madrisk-credit");
  await expandProvenance(assistant);
  await expect(assistant.locator(".provenance")).toContainText("credit_risk.get_nse");

  await assistant.getByRole("button", { name: /View grounding audit/i }).click();
  const modal = page.getByRole("dialog", { name: /Grounding audit/i });
  await expect(modal).toBeVisible();

  // The specialist that ran, and the tool call with the argument culled from the question.
  await expect(modal.locator(".audit-agents")).toContainText("nse-stress");
  await expect(modal.locator(".audit-calls")).toContainText("credit_risk.get_nse");
  await expect(modal.locator(".audit-call-args").first()).toContainText("=");

  // Entity resolution is shown even though it grounds no claim — the whole point of the ledger.
  await expect(modal.locator(".audit-calls")).toContainText("resolve_counterparty");

  // The EVALUATOR's model is named on purpose (P59) — an independent check the reader cannot
  // identify does not establish independence. Everything else stays out: no secret, no endpoint,
  // and never the name of the models that produced the answer.
  const modalText = await modal.innerText();
  expect(modalText).not.toMatch(/sk-[A-Za-z0-9_-]{8,}/);
  expect(modalText).not.toMatch(/gpt-5/i);
  expect(modalText).not.toMatch(/openrouter/i);
  expect(consoleErrors, `console errors: ${consoleErrors.join("; ")}`).toHaveLength(0);
});

test("the audit is keyboard operable and axe-clean", async ({ page }) => {
  await page.goto(UI);
  const assistant = await ask(page, "What is our Goldman Sachs NSE utilization?");
  await expect(assistant.locator(".markdown")).toContainText(/utilization/i, { timeout: 90000 });

  await assistant.getByRole("button", { name: /View grounding audit/i }).click();
  const modal = page.getByRole("dialog", { name: /Grounding audit/i });
  await expect(modal).toBeVisible();

  // Focus is moved into the dialog on open (P34/WS4).
  await expect(page.getByRole("button", { name: /Close grounding audit/i })).toBeFocused();

  const results = await new AxeBuilder({ page }).include(".arch-modal").analyze();
  const serious = results.violations.filter((v) => ["serious", "critical"].includes(v.impact ?? ""));
  expect(serious, JSON.stringify(serious, null, 2)).toHaveLength(0);

  await page.keyboard.press("Escape");
  await expect(modal).toBeHidden();
});

test("a turn that could not be grounded still exposes its audit", async ({ page }) => {
  // The turn the evaluator exists for: the system looked, nothing came back. The answer must not
  // look successful, AND the record of the attempt must still be reachable — this is the browser
  // check for the ProvenanceBlock gating defect caught in P58's self-review, so it has to open
  // the modal rather than merely read the message.
  await page.goto(UI);
  const assistant = await ask(page, "What is the NSE for Nonexistent Holdings PLC?");
  await expect(assistant.locator(".provenance")).toBeVisible({ timeout: 90000 });

  // Deliberately NOT asserted on the wording. This check broke three times on phrasing alone
  // ("couldn't" vs "can't" vs "does not appear") while the product was correct every time —
  // pinning a live model's prose tests the model, not the system. What must hold is structural:
  // the turn must not be dressed as a successful risk answer, and its audit must be reachable.
  await expect(assistant.locator(".badge-warning")).toHaveCount(0);
  await expect(assistant.locator(".badge-breach")).toHaveCount(0);

  await assistant.getByRole("button", { name: /View grounding audit/i }).click();
  const modal = page.getByRole("dialog", { name: /Grounding audit/i });
  await expect(modal).toBeVisible();
  // Either a recorded attempt or an explicit "no tools were called" — never a blank dialog.
  await expect(modal.locator(".audit-section").filter({ hasText: /Tool calls/ })).toBeVisible();
  // The system did look, and the audit says so — that is the evidence the popup exists to give.
  await expect(modal.locator(".audit-checks")).toContainText(/verified in code/i);
});

test("the verdict chip never outranks the code-computed badges", async ({ page }) => {
  // P46: a classification the code makes must not be contradicted by prose or a chip beside it.
  await page.goto(UI);
  const assistant = await ask(page, "Compare our Goldman Sachs NSE with its limit breaches.");
  await expect(assistant.locator(".markdown")).toContainText(/./, { timeout: 90000 });

  const chip = assistant.locator(".provenance-verdict");
  if ((await chip.count()) === 0) return; // evaluator not configured; nothing to check
  const limited = await assistant.locator(".badge-limitation, .badge-stale").count();
  if (limited > 0) {
    await expect(chip).toHaveText(/Partially grounded|Grounding unconfirmed|Check unavailable/);
  }
});

test("the audit opens from the collapsed provenance panel and returns focus to its button", async ({
  page,
}) => {
  // The audit is its own control, not the collapse toggle (P58). Collapsing the panel by default
  // must not make it harder to reach — it is the one thing a reader needs on a turn they distrust.
  await page.goto(UI);
  const assistant = await ask(page, "What is our Goldman Sachs NSE utilization?");
  await expect(assistant.locator(".markdown")).toContainText(/utilization/i, { timeout: 90000 });

  const toggle = assistant.locator(".provenance-toggle");
  await expect(toggle).toHaveAttribute("aria-expanded", "false");

  const auditBtn = assistant.getByRole("button", { name: /View grounding audit/i });
  await auditBtn.click();
  await expect(page.getByRole("dialog", { name: /Grounding audit/i })).toBeVisible();
  // Opening the audit is not a collapse toggle: the inline panel stays closed underneath it.
  await expect(toggle).toHaveAttribute("aria-expanded", "false");

  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog", { name: /Grounding audit/i })).toHaveCount(0);
  await expect(auditBtn).toBeFocused();
});

test("the audit paints above the whole app, including later messages", async ({ page }) => {
  // Regression: the dialog used to render INSIDE the assistant bubble, and `.bubble`'s entrance
  // animation left a resolved identity transform behind — making every message a stacking context
  // and trapping the overlay's z-index under the topbar, the composer and every later message. The
  // dialogs are portaled to document.body now; this pins that they cover what they overlap.
  test.setTimeout(240000);
  await page.goto(UI);
  const input = page.getByRole("textbox", { name: /Message ChennAI/i });
  await input.fill("What is our Goldman Sachs NSE utilization?");
  await input.press("Enter");
  const first = page.locator(".bubble.assistant").first();
  await expect(first.locator(".provenance")).toBeVisible({ timeout: 120000 });

  // A SECOND turn, so there is a later sibling bubble to be painted over by.
  await input.fill("And what about Deutsche Bank?");
  await input.press("Enter");
  await expect(page.locator(".bubble.assistant").nth(1).locator(".provenance")).toBeVisible({
    timeout: 120000,
  });

  // Open the audit on the FIRST answer, the one now buried under later content.
  await first.getByRole("button", { name: /View grounding audit/i }).click();
  await expect(page.getByRole("dialog", { name: /Grounding audit/i })).toBeVisible();

  // Whatever sits at each corner of the dialog must belong to the dialog, not to the page behind.
  const owners = await page.evaluate(() => {
    const modal = document.querySelector(".arch-modal.audit-modal") as HTMLElement;
    const r = modal.getBoundingClientRect();
    const points: [number, number][] = [
      [r.left + r.width / 2, r.top + r.height / 2],
      [r.left + 40, r.top + 30],
      [r.right - 40, r.bottom - 30],
    ];
    return points.map(([x, y]) => {
      const el = document.elementFromPoint(x, y);
      return el ? (modal.contains(el) ? "modal" : `${el.tagName}.${el.className}`) : "none";
    });
  });
  expect(owners, `elements painted over the dialog: ${owners.join(" | ")}`).toEqual([
    "modal",
    "modal",
    "modal",
  ]);
});
