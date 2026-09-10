import { test, expect, expandProvenance } from "./fixtures";

const UI = process.env.UI_URL ?? "http://localhost:5173";

// Phase 4 overall browser acceptance (handoff §8a): a cross-currency answer renders native + USD +
// FX provenance; a lineage-grounded S17 answer renders the chain + context traceably. Live stack.

async function ask(page: any, text: string) {
  const input = page.getByRole("textbox", { name: /Message ChennAI/i });
  await input.fill(text);
  await input.press("Enter");
  return page.locator(".bubble.assistant").last();
}

test("WS1 — a cross-currency answer renders native currency + USD + FX provenance", async ({
  page,
}) => {
  const consoleErrors: string[] = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
  page.on("pageerror", (e) => consoleErrors.push(e.message));
  await page.goto(UI);

  const assistant = await ask(page, "What is Deutsche Bank's NSE and utilization? Show the currency.");
  await expect(assistant.locator(".provenance")).toContainText("madrisk-credit", { timeout: 90000 });
  // The native (EUR) figure alongside USD — the FX-aware money display — appears in the grounded
  // answer (narration + provenance claims), regardless of nano narration phrasing. The claims are
  // only in the DOM once the panel is open, so expand it before allowing that second source.
  await expandProvenance(assistant);
  await expect(assistant).toContainText(/€|EUR/);
  await expect(assistant).toContainText(/\$/);

  const bodyText = await page.locator("body").innerText();
  expect(bodyText).not.toMatch(/sk-[A-Za-z0-9_-]{8,}/);
  expect(bodyText).not.toContain("OPENAI_API_KEY");
  expect(consoleErrors, `console errors: ${consoleErrors.join("; ")}`).toHaveLength(0);
});

test("WS2 — a lineage-grounded S17 answer renders the chain + owning desk + document", async ({
  page,
}) => {
  await page.goto(UI);
  const assistant = await ask(
    page,
    "Where does the FX rate used in NSE reporting come from, and which desk and document cover it?",
  );
  await expect(assistant.locator(".markdown")).toContainText(/FX Rates Feed|FX Conversion/, {
    timeout: 90000,
  });
  await expect(assistant.locator(".markdown")).toContainText(/DSK-FX-FLOW|FX & Rates/);
  await expect(assistant.locator(".markdown")).toContainText(/DOC-002|Runbook/);
  // Grounded in the Atlatica knowledge layer — named on the claim cards, so open the panel.
  await expandProvenance(assistant);
  await expect(assistant.locator(".provenance")).toContainText(/atlatica/i);
});
