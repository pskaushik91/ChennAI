import { test, expect } from "./fixtures";

const UI = process.env.UI_URL ?? "http://localhost:5173";

// Phase 4 (WS4): full keyboard-only operability — no mouse events. Tab/Shift-Tab/Enter/arrows/Esc
// must suffice to send an S1 question, open the model pane and set one agent to Luna, create/
// switch/rename a conversation, and start a New chat. Drives the real stack (`make dev-up`).

test("keyboard-only — send a question, use the model pane, and manage conversations", async ({
  page,
}) => {
  const consoleErrors: string[] = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
  page.on("pageerror", (e) => consoleErrors.push(e.message));

  await page.goto(UI);

  // Composer is focused on load; type + Enter sends an S1 question (no mouse).
  await expect(page.getByRole("textbox", { name: /Message ChennAI/i })).toBeFocused();
  await page.keyboard.type("What is our Goldman Sachs NSE utilization?");
  await page.keyboard.press("Enter");
  const assistant = page.locator(".bubble.assistant").last();
  await expect(assistant.locator(".badge-warning")).toHaveText("WARNING", { timeout: 90000 });

  // Open the model pane from the keyboard (focus the Models button, Enter).
  const modelsBtn = page.getByRole("button", { name: /^Models$/i });
  await modelsBtn.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: /Model selection/i });
  await expect(dialog).toBeVisible();
  // Focus moved into the dialog (Esc-closable, focus-trapped).
  await expect(page.getByRole("button", { name: /Close model pane/i })).toBeFocused();

  // Set the NSE / Stress agent to Luna via keyboard (activate its radio).
  const lunaRadio = dialog.locator('[data-agent="nse-stress"][data-model="gpt-5.6-luna"]');
  await lunaRadio.focus();
  await page.keyboard.press("Enter");
  await expect(lunaRadio).toHaveAttribute("aria-checked", "true");

  // Esc closes the pane and returns focus to the Models trigger.
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(modelsBtn).toBeFocused();

  // Create a new conversation from the keyboard; composer regains focus.
  const newChat = page.getByRole("button", { name: /New chat/i });
  await newChat.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("textbox", { name: /Message ChennAI/i })).toBeFocused();
  await expect(page.locator(".conversation-item")).toHaveCount(2);

  // Rename the active conversation via its keyboard-reachable rename control.
  const renameBtn = page.locator(".conversation-item.active .conversation-edit");
  await renameBtn.focus();
  await page.keyboard.press("Enter");
  const renameInput = page.getByRole("textbox", { name: /Conversation title/i });
  await expect(renameInput).toBeFocused();
  await page.keyboard.press("Control+A");
  await page.keyboard.type("Renamed via keyboard");
  await page.keyboard.press("Enter");
  await expect(page.locator(".conversation-item.active")).toContainText("Renamed via keyboard");

  // Switch to the other conversation with the keyboard.
  const others = page.locator(".conversation-item:not(.active) .conversation-select");
  await others.first().focus();
  await page.keyboard.press("Enter");
  await expect(page.locator(".conversation-item.active")).not.toContainText("Renamed via keyboard");

  // Delete a conversation with the keyboard only. The row controls are `visibility: hidden` until
  // hover-or-active, and hidden elements are not focusable — hence the ACTIVE row.
  const countBefore = await page.locator(".conversation-item").count();
  const deleteBtn = page.locator(".conversation-item.active .conversation-delete");
  await deleteBtn.focus();
  await page.keyboard.press("Enter");

  // Cancel receives focus, so Enter here must be the SAFE choice, not the destructive one.
  const cancelBtn = page.locator(".conversation-item.active .conversation-cancel");
  await expect(cancelBtn).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator(".conversation-item")).toHaveCount(countBefore);

  // Re-open and confirm, reaching Yes from Cancel with Tab.
  await deleteBtn.focus();
  await page.keyboard.press("Enter");
  await expect(cancelBtn).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.locator(".conversation-item.active .conversation-confirm")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator(".conversation-item")).toHaveCount(countBefore - 1);

  expect(consoleErrors, `console errors: ${consoleErrors.join("; ")}`).toHaveLength(0);
});
