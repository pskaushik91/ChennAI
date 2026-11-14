/**
 * Helpers shared by the browser specs (refactor plan T1.4, R-21) — each used to be copied into
 * up to five spec files. Specs navigate with `page.goto("/")`; the origin is `baseURL` in
 * playwright.config.ts, which comes from the generated `src/endpoints.generated.ts`.
 */
import AxeBuilder from "@axe-core/playwright";
import type { Locator, Page } from "@playwright/test";

/** Type a question into the composer, submit with Enter, and return the reply bubble. */
export async function ask(page: Page, text: string): Promise<Locator> {
  const input = page.getByRole("textbox", { name: /Message ChennAI/i });
  await input.fill(text);
  await input.press("Enter");
  return page.locator(".bubble.assistant").last();
}

/** Serious or critical axe violations against WCAG 2.1 A/AA on the current page. */
export async function seriousOrCritical(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  return results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
}

/** One line per violation, for an assertion message. */
export function fmtViolations(violations: { id: string; impact?: string | null; nodes: unknown[] }[]): string {
  return violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.length} node(s)`).join("; ");
}
