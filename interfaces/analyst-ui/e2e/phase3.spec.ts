import { test, expect, expandProvenance } from "./fixtures";

const UI = process.env.UI_URL ?? "http://localhost:5173";

// Phase-3 browser flows (WS5): per-agent model pane, multi-conversation sidebar +
// history persistence, and streaming render. Drives the REAL stack with the live LLM
// (`make dev-up`); Phase-2 flows live in chat.spec.ts and must also stay green.

async function ask(page: any, text: string) {
  const input = page.getByRole("textbox", { name: /Message ChennAI/i });
  await input.fill(text);
  await input.press("Enter");
  return page.locator(".bubble.assistant").last();
}

test("model pane lists orchestrator + 6 agents and applies a per-agent Luna override", async ({
  page,
}) => {
  const consoleErrors: string[] = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
  page.on("pageerror", (e) => consoleErrors.push(e.message));
  await page.goto(UI);

  await page.getByRole("button", { name: "Models" }).click();
  const pane = page.locator(".model-pane");
  await expect(pane).toBeVisible();
  for (const agent of [
    "Orchestrator", "NSE / Stress", "LimMon Limits", "JIRA",
    "Capital & RWA", "GSST / HVAR", "Release Notes",
  ]) {
    await expect(pane.getByText(agent)).toBeVisible();
  }
  // Default: 7 nano selections.
  await expect(pane.locator('.model-choice.selected:has-text("nano")')).toHaveCount(7);

  // Set NSE/Stress to Luna and capture the outgoing request body.
  await pane.locator('[data-agent="nse-stress"][data-model="gpt-5.6-luna"]').click();
  await expect(pane.locator('.model-choice.selected:has-text("Luna")')).toHaveCount(1);

  const requestPromise = page.waitForRequest(
    (r: any) => r.url().includes("/api/v1/chat") && r.method() === "POST",
  );
  const assistant = await ask(page, "What is our Goldman Sachs NSE utilization?");
  const request = await requestPromise;
  const body = JSON.parse(request.postData() ?? "{}");
  expect(body.agent_models).toEqual({ "nse-stress": "gpt-5.6-luna" });

  // The API honored the override: a grounded provenance-carrying answer came back.
  await expect(assistant.locator(".markdown")).toContainText(/utilization/i, { timeout: 120000 });
  await expect(assistant.locator(".provenance")).toContainText("madrisk-credit");
  expect(consoleErrors, `console errors: ${consoleErrors.join("; ")}`).toHaveLength(0);
});

test("streaming renders progress stages before the final grounded answer", async ({ page }) => {
  await page.goto(UI);
  await page.getByRole("button", { name: /New chat/i }).click();
  const input = page.getByRole("textbox", { name: /Message ChennAI/i });
  await input.fill("What is the NSE utilization for Deutsche Bank?");
  await input.press("Enter");

  // A live progress stage from the SSE stream shows in the pending bubble.
  const note = page.locator(".pending-note[data-stage]");
  await expect(note).toBeVisible({ timeout: 15000 });
  await expect
    .poll(async () => note.getAttribute("data-stage"), { timeout: 30000 })
    .not.toBe("connecting");

  // Then the final grounded answer replaces it.
  const assistant = page.locator(".bubble.assistant").last();
  await expect(assistant.locator(".markdown")).toContainText(/utilization/i, { timeout: 120000 });
  await expandProvenance(assistant);
  await expect(assistant.locator(".provenance")).toContainText("credit_risk.get_nse");
});

test("multi-conversation sidebar isolates and persists history", async ({ page }) => {
  await page.goto(UI);
  await page.getByRole("button", { name: /New chat/i }).click();

  const assistant = await ask(page, "Which counterparties do you have data on?");
  await expect(assistant.locator(".markdown")).toContainText(/counterpart/i, { timeout: 120000 });
  const firstCount = await page.locator(".bubble").count();
  expect(firstCount).toBeGreaterThanOrEqual(2);

  // New chat starts an empty, isolated conversation; the old one stays in the sidebar.
  await page.getByRole("button", { name: /New chat/i }).click();
  await expect(page.locator(".bubble")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: /Ask a counterparty credit risk question/i })).toBeVisible();

  // Switch back: the history is restored without a new request.
  await page.locator(".conversation-select", { hasText: /Which counterparties/i }).click();
  await expect(page.locator(".bubble")).toHaveCount(firstCount);

  // Reload: history persists per conversation.
  await page.reload();
  await page.locator(".conversation-select", { hasText: /Which counterparties/i }).click();
  await expect(page.locator(".bubble")).toHaveCount(firstCount);
});

test("a conversation can be renamed from the sidebar", async ({ page }) => {
  await page.goto(UI);
  await page.getByRole("button", { name: /New chat/i }).click();
  const item = page.locator(".conversation-item.active");
  await item.hover();
  await item.locator(".conversation-edit").click();
  const input = page.getByRole("textbox", { name: "Conversation title" });
  await input.fill("My renamed thread");
  await input.press("Enter");
  await expect(page.locator(".conversation-select", { hasText: "My renamed thread" })).toBeVisible();
});

test("a conversation can be deleted from the sidebar, with confirmation", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
  page.on("pageerror", (e) => consoleErrors.push(String(e)));

  await page.goto(UI);
  // Start from a known state: three conversations, each with a distinguishable title.
  await page.evaluate(() => localStorage.removeItem("chennai.conversations.v2"));
  await page.reload();
  for (const title of ["Alpha thread", "Beta thread"]) {
    await page.getByRole("button", { name: /New chat/i }).click();
    const item = page.locator(".conversation-item.active");
    await item.hover();
    await item.locator(".conversation-edit").click();
    const input = page.getByRole("textbox", { name: "Conversation title" });
    await input.fill(title);
    await input.press("Enter");
  }
  const before = await page.locator(".conversation-item").count();
  expect(before).toBeGreaterThanOrEqual(3);

  // Cancel is non-destructive.
  const beta = page.locator(".conversation-item", { hasText: "Beta thread" });
  await beta.hover();
  await beta.locator(".conversation-delete").click();
  await expect(page.getByRole("group", { name: "Delete Beta thread?" })).toBeVisible();
  await page.getByRole("button", { name: "Cancel deleting Beta thread" }).click();
  await expect(page.locator(".conversation-item")).toHaveCount(before);

  // Confirm removes it — and issues the real browser DELETE, which always preflights. A
  // TestClient never sends an OPTIONS, so this is the only place the CORS path is exercised.
  const [deleteReq, deleteResp] = await Promise.all([
    page.waitForRequest((r) => r.method() === "DELETE" && r.url().includes("/api/v1/conversations/")),
    page.waitForResponse((r) => r.request().method() === "DELETE"),
    (async () => {
      await beta.hover();
      await beta.locator(".conversation-delete").click();
      await page.getByRole("button", { name: "Confirm delete Beta thread" }).click();
    })(),
  ]);
  expect(deleteReq.url()).toContain("/api/v1/conversations/");
  expect(deleteResp.status()).toBe(200);
  await expect(page.locator(".conversation-item")).toHaveCount(before - 1);
  await expect(page.locator(".conversation-select", { hasText: "Beta thread" })).toHaveCount(0);

  // A delete survives a reload (localStorage was rewritten, not just the in-memory list).
  await page.reload();
  await expect(page.locator(".conversation-select", { hasText: "Beta thread" })).toHaveCount(0);

  // Deleting every remaining conversation must leave exactly ONE fresh one, never zero.
  for (let guard = 0; guard < 10; guard++) {
    const remaining = await page.locator(".conversation-item").count();
    if (remaining <= 1) break;
    const first = page.locator(".conversation-item").first();
    await first.hover();
    await first.locator(".conversation-delete").click();
    await first.locator(".conversation-confirm").click();
    await expect(page.locator(".conversation-item")).toHaveCount(remaining - 1);
  }
  await expect(page.locator(".conversation-item")).toHaveCount(1);

  // Delete the last one: the list refills with a fresh empty conversation.
  const last = page.locator(".conversation-item").first();
  await last.hover();
  await last.locator(".conversation-delete").click();
  await last.locator(".conversation-confirm").click();
  await expect(page.locator(".conversation-item")).toHaveCount(1);
  await expect(page.locator(".bubble")).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: /Ask a counterparty credit risk question/i }),
  ).toBeVisible();

  expect(consoleErrors, `console errors: ${consoleErrors.join("; ")}`).toHaveLength(0);
});

test("model toggle shows the full model names", async ({ page }) => {
  await page.goto(UI);
  await page.getByRole("button", { name: "Models" }).click();
  const pane = page.locator(".model-pane");
  await expect(pane.locator('.model-choice[data-model="gpt-5.4-nano"]').first()).toHaveText("GPT 5.4 nano");
  await expect(pane.locator('.model-choice[data-model="gpt-5.6-luna"]').first()).toHaveText("GPT 5.6 Luna");
});

test("System Architecture overlay shows the flowchart and block details on hover", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
  page.on("pageerror", (e) => consoleErrors.push(e.message));
  await page.goto(UI);

  await page.getByRole("button", { name: "About ChennAI" }).click();
  await page.getByRole("tab", { name: "System Architecture" }).click();
  const modal = page.locator(".arch-modal");
  await expect(modal).toBeVisible();

  // The layered spine starts at the Chat UI: Interface → Orchestration → sub-agents → MCP → source systems.
  for (const title of ["Interface", "Orchestration", "Specialist sub-agents", "Tool gateway", "Source systems"]) {
    await expect(modal.locator(".arch-layer-title", { hasText: new RegExp(`^${title}$`, "i") })).toBeVisible();
  }
  await expect(modal.locator(".arch-layer-title", { hasText: /^User$/i })).toHaveCount(0);

  // Default hint until a block is hovered.
  await expect(modal.locator(".arch-detail-hint")).toBeVisible();

  // Hover a sub-agent block → its role + exact tools appear in the live detail panel.
  await modal.locator('.arch-node[data-block-id="agent-nse-stress"]').hover();
  const detail = modal.locator(".arch-detail");
  await expect(detail).toContainText(/exposure . stress specialist/i);
  await expect(detail.locator("code", { hasText: "credit_risk.get_nse" })).toBeVisible();

  // Hover the MCP gateway → tools grouped by domain.
  await modal.locator('.arch-node[data-block-id="mcp"]').hover();
  await expect(detail).toContainText("credit_risk (MadRisk Credit)");

  // Hover a source system → its exposed REST endpoints (exact match — a tool→endpoint mapping
  // line also contains this path).
  await modal.locator('.arch-node[data-block-id="svc-marina"]').hover();
  await expect(detail.getByText("GET /api/v1/rwa/desks", { exact: true })).toBeVisible();

  // Closes cleanly via the × button.
  await modal.getByRole("button", { name: /Close about ChennAI/i }).click();
  await expect(page.locator(".arch-modal")).toHaveCount(0);
  expect(consoleErrors, `console errors: ${consoleErrors.join("; ")}`).toHaveLength(0);
});

test("clear all chats wipes the sidebar in one action, with confirmation", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
  page.on("pageerror", (e) => consoleErrors.push(String(e)));

  await page.goto(UI);
  await page.evaluate(() => localStorage.removeItem("chennai.conversations.v2"));
  await page.reload();
  for (const title of ["Gamma thread", "Delta thread"]) {
    await page.getByRole("button", { name: /New chat/i }).click();
    const item = page.locator(".conversation-item.active");
    await item.hover();
    await item.locator(".conversation-edit").click();
    const input = page.getByRole("textbox", { name: "Conversation title" });
    await input.fill(title);
    await input.press("Enter");
  }
  const before = await page.locator(".conversation-item").count();
  expect(before).toBeGreaterThanOrEqual(3);

  // Cancel is non-destructive, and so is Escape.
  await page.getByRole("button", { name: "Clear all chats" }).click();
  const dialog = page.getByRole("dialog", { name: "Clear all chats" });
  await expect(dialog).toContainText("This will delete all chats.");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(page.locator(".conversation-item")).toHaveCount(before);

  await page.getByRole("button", { name: "Clear all chats" }).click();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(page.locator(".conversation-item")).toHaveCount(before);

  // Confirming purges every conversation server-side — one real browser DELETE per conversation,
  // each preflighted — and leaves exactly one fresh conversation, never zero. The statuses are
  // collected before the reload below, which would otherwise cut short any still in flight.
  const deleted: number[] = [];
  page.on("response", (r) => {
    if (r.request().method() === "DELETE") deleted.push(r.status());
  });
  await page.getByRole("button", { name: "Clear all chats" }).click();
  await dialog.getByRole("button", { name: "Delete all chats" }).click();

  await expect.poll(() => deleted.length, { timeout: 15000 }).toBeGreaterThanOrEqual(before);
  expect(deleted.every((s) => s === 200), `DELETE statuses: ${deleted.join(",")}`).toBe(true);

  await expect(page.locator(".conversation-item")).toHaveCount(1);
  await expect(page.locator(".conversation-select", { hasText: "Gamma thread" })).toHaveCount(0);
  await expect(page.locator(".bubble")).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: /Ask a counterparty credit risk question/i }),
  ).toBeVisible();

  // The clear survives a reload: localStorage was rewritten, not just the in-memory list.
  await page.reload();
  await expect(page.locator(".conversation-item")).toHaveCount(1);
  await expect(page.locator(".conversation-select", { hasText: "Delta thread" })).toHaveCount(0);

  expect(consoleErrors, `console errors: ${consoleErrors.join("; ")}`).toHaveLength(0);
});
