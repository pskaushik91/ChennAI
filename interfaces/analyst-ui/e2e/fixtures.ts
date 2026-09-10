/**
 * Shared Playwright fixture that seeds the demo sign-in gate (P48).
 *
 * Every spec written before the gate navigates to `/` and immediately touches the chat surface, so
 * all of them would fail behind it. Rather than edit each spec, this overrides the built-in `page`
 * fixture and installs an init script that marks the tab signed in.
 *
 * Why override `page` rather than use an auto-fixture or `storageState`:
 *   - it applies before any `page.goto()`, with no per-test opt-in;
 *   - `addInitScript` re-runs on every document, so `page.reload()` stays signed in (three specs
 *     depend on that);
 *   - `storageState` does not carry `sessionStorage`, which is where the flag lives.
 *
 * Two things to know:
 *   1. `e2e/login.spec.ts` must NOT import from here — it imports the base `test` so it can
 *      exercise the real gate.
 *   2. The script is bound to the `page` fixture, so a page created later via
 *      `context.newPage()` is deliberately NOT seeded (login.spec.ts relies on that to prove the
 *      per-tab session semantics).
 */
import { test as base, expect, type Locator } from "@playwright/test";

import { SESSION_KEY } from "../src/session";

export const test = base.extend({
  page: async ({ page }, use) => {
    await page.addInitScript(
      ([key]) => {
        try {
          window.sessionStorage.setItem(key, "1");
        } catch {
          /* storage blocked — the gate will show and the spec will say so plainly */
        }
      },
      [SESSION_KEY],
    );
    await use(page);
  },
});

export { expect };

/**
 * Expand an assistant bubble's provenance panel.
 *
 * The panel is collapsed by default, and collapsing UNMOUNTS its body — so any assertion that
 * reads a tool name, a correlation ID or a claim card out of `.provenance` has to open it first.
 * Assertions that only need the source systems, as-of date or data quality can stay as they are:
 * the collapsed header states those three in its digest.
 *
 * Idempotent, so a spec can call it without tracking whether the panel is already open.
 */
export async function expandProvenance(assistant: Locator) {
  const toggle = assistant.locator(".provenance-toggle");
  await expect(toggle).toBeVisible({ timeout: 90000 });
  if ((await toggle.getAttribute("aria-expanded")) === "false") await toggle.click();
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
}
