// Captures real screens of the running ChennAI chat UI for the demo video.
// Usage: node capture.mjs <outDir>   (stack must be up: `make dev-up`)
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const uiDir = path.resolve(here, "../../interfaces/analyst-ui");
const require = createRequire(path.join(uiDir, "package.json"));
const { chromium } = require("playwright");

const OUT = path.resolve(process.argv[2] || "./captures");
const ONLY = process.argv[3] ? process.argv[3].split(",") : null;
fs.mkdirSync(OUT, { recursive: true });
const BASE = "http://localhost:5173";
const VW = 1280, VH = 720, DSF = 3;

const RECT_SELECTORS = {
  topbar: ".topbar", sidebar: ".sidebar", composer: ".composer", conversation: "main.conversation",
  user: ".bubble.user >> nth=-1", assistant: ".bubble.assistant >> nth=-1",
  provenance: ".bubble.assistant >> nth=-1 >> .provenance",
  badge: ".bubble.assistant >> nth=-1 >> [class*='badge-']",
  auditBtn: ".bubble.assistant >> nth=-1 >> .provenance-audit-btn",
  verdict: ".bubble.assistant >> nth=-1 >> .provenance-verdict",
  table: ".bubble.assistant >> nth=-1 >> .markdown table",
  auditModal: ".audit-modal", archModal: ".arch-modal",
  stamp: ".bubble.assistant >> nth=-1 >> .config-stamp",
  cost: ".conv-cost", costTip: ".conv-cost-tip",
  canvasModal: ".canvas-modal", canvasTree: ".canvas-tree", inspector: ".canvas-inspector",
  savebar: ".canvas-savebar", guardrails: "section.canvas-section:has(.canvas-rules)",
};

async function rects(page) {
  const out = {};
  for (const [k, sel] of Object.entries(RECT_SELECTORS)) {
    const loc = page.locator(sel).first();
    if (await loc.count()) { const b = await loc.boundingBox(); if (b) out[k] = b; }
  }
  return out;
}
async function shot(page, name) {
  await page.screenshot({ path: path.join(OUT, `${name}.png`) });
  fs.writeFileSync(path.join(OUT, `${name}.json`), JSON.stringify(await rects(page), null, 1));
}

async function askCapture(page, id, question, { typing = false, stream = false } = {}) {
  const input = page.getByRole("textbox", { name: /Message ChennAI/i });
  if (typing) {
    await input.click();
    const box = await page.locator(".composer-wrap").boundingBox();
    fs.writeFileSync(path.join(OUT, `${id}-type.json`), JSON.stringify({ box, n: question.length }));
    for (let i = 1; i <= question.length; i++) {
      await input.pressSequentially(question[i - 1]);
      await page.screenshot({ path: path.join(OUT, `${id}-type-${String(i).padStart(3, "0")}.png`), clip: box });
    }
  } else {
    await input.fill(question);
  }
  await shot(page, `${id}-typed`);
  const t0 = Date.now();
  await input.press("Enter");
  const pending = page.locator(".bubble.pending");
  const notes = [];
  let i = 0, last = "";
  // poll until the pending bubble is gone
  await pending.waitFor({ state: "visible", timeout: 10000 }).catch(() => {});
  while ((await pending.count()) > 0 && Date.now() - t0 < 170000) {
    const note = (await page.locator(".pending-note").first().innerText().catch(() => "")) || "";
    if (stream && note !== last) {
      last = note;
      const n = `${id}-stream-${String(i++).padStart(2, "0")}`;
      await page.screenshot({ path: path.join(OUT, `${n}.png`) });
      notes.push({ n, t: Date.now() - t0, note });
    } else {
      await page.waitForTimeout(80);
    }
  }
  fs.writeFileSync(path.join(OUT, `${id}-stream.json`), JSON.stringify({ ms: Date.now() - t0, notes }, null, 1));
  await page.waitForTimeout(600);
  await shot(page, `${id}-final`);
  // tall capture: whole answer in one frame
  await page.setViewportSize({ width: VW, height: 2200 });
  await page.waitForTimeout(300);
  await shot(page, `${id}-tall`);
  const toggle = page.locator(".bubble.assistant").last().locator(".provenance-toggle");
  if (await toggle.count()) {
    if ((await toggle.getAttribute("aria-expanded")) === "false") await toggle.click();
    await page.waitForTimeout(300);
    await shot(page, `${id}-tall-prov`);
    await toggle.click();
  }
  await page.setViewportSize({ width: VW, height: VH });
  await page.waitForTimeout(300);
  console.log(`[${id}] done in ${Date.now() - t0}ms; stream notes: ${notes.map((x) => x.note).join(" | ")}`);
}

const QUESTIONS = [
  ["q1", process.env.Q1 || "What is Northwind's NSE utilization, and is it close to any of its limits?", { typing: true, stream: true }],
  ["q1b", process.env.Q1B || "And what about Marlow?", { stream: true }],
  ["q2", "Which five counterparties have the highest NSE utilization?", {}],
  ["q3", "Which counterparties are in breach of their limits today?", {}],
  ["q4", "What drove the RWA movement this quarter, and where does CET1 stand?", {}],
  ["q5", "Is anything blocking the latest release?", {}],
  ["q6", "What is Meridian's exposure?", {}],
  ["q7", "What is the 10-day HVAR for each trading portfolio, and how has it changed?", {}],
  ["q8", "What happens to Marlow's exposure under the 2008 crisis replay?", {}],
  ["q9", "How has Northwind's NSE utilization moved over the last three month-ends?", {}],
  ["q10", "What is Barrow's exposure in sterling and in USD, and which FX rate was used?", {}],
];

const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: VW, height: VH }, deviceScaleFactor: DSF });
const page = await ctx.newPage();
const responses = [];
page.on("response", async (r) => {
  if (r.url().includes("/api/v1/chat")) {
    try { responses.push({ url: r.url(), status: r.status(), body: await r.text() }); } catch { /* aborted */ }
  }
});

await page.goto(BASE + "/");
await page.waitForLoadState("networkidle");
await page.evaluate(() => document.fonts.ready);
await page.screenshot({ path: path.join(OUT, "login.png") });
await page.locator("#login-username").fill("test");
await page.locator("#login-password").fill("test");
await page.locator(".login-submit").click();
await page.getByRole("heading", { name: /Ask a counterparty credit risk question/i }).waitFor();
await page.waitForTimeout(400);
await shot(page, "empty");

for (const [id, q, opts] of QUESTIONS) {
  if (ONLY && !ONLY.includes(id)) continue;
  try {
    if (id !== "q1" && id !== "q1b") {
      await page.getByRole("button", { name: /New chat/i }).click();
      await page.waitForTimeout(300);
    }
    await askCapture(page, id, q, opts);
    if (id === "q1") {
      // the end of the answer (notice + provenance digest), then provenance expanded + the audit
      await page.locator("main.conversation").evaluate((el) => el.scrollTo(0, el.scrollHeight));
      await page.waitForTimeout(400);
      await shot(page, "q1-end");
      const a = page.locator(".bubble.assistant").last();
      await a.locator(".provenance-toggle").click();
      await page.waitForTimeout(300);
      await a.locator(".provenance").scrollIntoViewIfNeeded();
      await shot(page, "q1-prov");
      await a.locator(".provenance-audit-btn").click();
      await page.locator(".audit-modal").waitFor();
      await page.waitForTimeout(400);
      await shot(page, "q1-audit");
      await page.setViewportSize({ width: VW, height: 2400 });
      await page.waitForTimeout(300);
      await shot(page, "q1-audit-tall");
      await page.setViewportSize({ width: VW, height: VH });
      await page.keyboard.press("Escape");
      await a.locator(".provenance-toggle").click();
      await page.waitForTimeout(200);
      await page.locator(".conv-cost-btn").hover();
      await page.locator(".conv-cost-tip").waitFor();
      await page.waitForTimeout(300);
      await shot(page, "q1-cost");
      await page.mouse.move(640, 400);
      await page.waitForTimeout(200);
    }
  } catch (e) {
    console.log(`[${id}] FAILED: ${e.message.split("\n")[0]}`);
  }
}

// Agent Canvas: the tree, one agent's tabs, a real save, its history, an answer under the edit,
// then the edit is reset through the API so the shared configuration is left as it was found.
const API = "http://localhost:8400/api/v1/agents";
async function canvasRevision() { return (await (await page.request.get(API)).json()).revision; }
if (!ONLY || ONLY.includes("canvas")) try {
  const startRev = await canvasRevision();
  await page.getByRole("button", { name: "Agent Canvas" }).click();
  const dialog = page.getByRole("dialog", { name: "Agent Canvas" });
  await dialog.waitFor();
  await page.waitForTimeout(700);
  await shot(page, "canvas");
  await dialog.getByRole("button", { name: /^LimMon Limits, Specialist, model / }).click();
  await page.waitForTimeout(400);
  for (const tab of ["Model", "Prompt", "Settings"]) {
    await dialog.getByRole("tab", { name: tab }).click();
    await page.waitForTimeout(400);
    await shot(page, `canvas-${tab.toLowerCase()}`);
  }
  await dialog.getByRole("tab", { name: "Prompt" }).click();
  await dialog.locator("section.canvas-section:has(.canvas-rules)").evaluate((el) => el.scrollIntoView({ block: "start" }));
  await page.waitForTimeout(400);
  await shot(page, "canvas-guardrails");
  await dialog.getByRole("tab", { name: "Model" }).click();
  await dialog.getByText("openai/gpt-6-luna", { exact: true }).click();
  await page.waitForTimeout(400);
  await page.mouse.move(5, 5);
  await page.waitForTimeout(200);
  await shot(page, "canvas-draft");
  await dialog.getByRole("button", { name: "Save for everyone" }).click();
  const confirmBox = page.getByRole("alertdialog");
  await confirmBox.waitFor();
  await page.waitForTimeout(300);
  await shot(page, "canvas-confirm");
  await confirmBox.getByRole("button", { name: "Save for everyone" }).click();
  await dialog.getByRole("button", { name: /^LimMon Limits,.*edited$/ }).waitFor({ timeout: 15000 });
  await page.waitForTimeout(500);
  await shot(page, "canvas-saved");
  await dialog.getByRole("button", { name: "History" }).click();
  await page.waitForTimeout(800);
  await shot(page, "canvas-history");
  await dialog.locator(".canvas-panel li button, .canvas-panel [role=button]").nth(1).click().catch(() => {});
  await page.waitForTimeout(700);
  await page.mouse.move(5, 5);
  // the newest revisions at the top of the list, the selected one's detail in view below it
  await dialog.locator(".history-list").evaluate((el) => { el.scrollTop = 0; }).catch(() => {});
  await dialog.locator(".history-panel .canvas-panel").evaluate((el) => { el.scrollTop = el.scrollHeight; }).catch(() => {});
  await page.waitForTimeout(400);
  await shot(page, "canvas-revision");
  await page.keyboard.press("Escape");
  await page.waitForTimeout(400);
  await page.getByRole("button", { name: /New chat/i }).click();
  await page.waitForTimeout(300);
  await askCapture(page, "q11", "Which counterparties are in breach of their limits today?", {});
  const rev = await canvasRevision();
  if (rev !== startRev) {
    const r = await page.request.delete(`${API}/limmon?expected_revision=${rev}`);
    console.log(`[canvas] reset LimMon: HTTP ${r.status()}, revision ${rev} -> ${await canvasRevision()}`);
  }
} catch (e) { console.log(`[canvas] FAILED: ${e.message.split("\n")[0]}`); }

// light theme
if (!ONLY) try {
  await page.getByRole("button", { name: /switch to light theme/i }).click();
  await page.waitForTimeout(400);
  await shot(page, "light");
  await page.getByRole("button", { name: /switch to dark theme/i }).click();
} catch (e) { console.log(`[extras] FAILED: ${e.message.split("\n")[0]}`); }

fs.writeFileSync(path.join(OUT, "responses.json"), JSON.stringify(responses, null, 1));
await browser.close();
console.log("capture complete");
