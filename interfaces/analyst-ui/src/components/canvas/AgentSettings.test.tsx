// Agent Canvas settings (P83, plan T4.4): max tool iterations, the Enabled switch, the Off card,
// and the answer chip when the grounding evaluator is off.
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import type { AgentCanvasResponse } from "../../types";
import { ConfigStamp } from "../ConfigStamp";
import { AgentCanvas } from "./AgentCanvas";
import { CANVAS } from "./fixture";
import { changesSince } from "./history";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const WRITABLE: AgentCanvasResponse = { ...CANVAS, writable: true, revision: 3 };

function serve(canvas: AgentCanvasResponse, saved: AgentCanvasResponse = canvas) {
  const fetchMock = vi.fn(async (_url: string, init?: RequestInit) => ({
    ok: true, status: 200, json: async () => (init?.method === "PUT" ? saved : canvas),
  }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function openSettings(label: RegExp) {
  render(<AgentCanvas onClose={() => {}} />);
  await userEvent.click(await screen.findByRole("button", { name: label }));
  await userEvent.click(screen.getByRole("tab", { name: "Settings" }));
}

async function saveAndConfirm() {
  await userEvent.click(screen.getByRole("button", { name: "Save for everyone" }));
  await userEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Save for everyone" }));
}

function putBody(fetchMock: ReturnType<typeof serve>) {
  const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === "PUT")!;
  return JSON.parse(String(init!.body));
}

test("switching a specialist off states the consequence and saves only enabled: false", async () => {
  const fetchMock = serve(WRITABLE);
  await openSettings(/^LimMon Limits,/);
  const toggle = screen.getByRole("switch", { name: "Enabled" });
  expect(toggle.getAttribute("aria-checked")).toBe("true");
  expect(screen.getByText("Questions that need this specialist will report it as unavailable.")).toBeTruthy();
  await userEvent.click(toggle);
  expect(toggle.getAttribute("aria-checked")).toBe("false");
  await saveAndConfirm();
  await waitFor(() => expect(fetchMock.mock.calls.some(([, i]) => i?.method === "PUT")).toBe(true));
  expect(putBody(fetchMock).override).toEqual({ model: null, prompt: null, max_iters: null, enabled: false });
});

test("max tool iterations saves a changed value and refuses one out of range", async () => {
  const fetchMock = serve(WRITABLE);
  await openSettings(/^LimMon Limits,/);
  const stepper = screen.getByRole("spinbutton", { name: "Max tool iterations" });
  await userEvent.clear(stepper);
  expect(screen.getByText("Max tool iterations must be a whole number from 1 to 8.")).toBeTruthy();
  await userEvent.type(stepper, "9");
  expect(screen.getByText("Max tool iterations must be a whole number from 1 to 8.")).toBeTruthy();
  expect((screen.getByRole("button", { name: "Save for everyone" }) as HTMLButtonElement).disabled).toBe(true);
  await userEvent.clear(stepper);
  await userEvent.type(stepper, "2");
  await saveAndConfirm();
  await waitFor(() => expect(fetchMock.mock.calls.some(([, i]) => i?.method === "PUT")).toBe(true));
  expect(putBody(fetchMock).override.max_iters).toBe(2);
});

test("a prompt save keeps a switched-off agent off", async () => {
  const off = { ...WRITABLE, nodes: WRITABLE.nodes.map((n) => (n.name === "limmon"
    ? { ...n, modified: true, override: { enabled: false } } : n)) };
  const fetchMock = serve(off);
  render(<AgentCanvas onClose={() => {}} />);
  await userEvent.click(await screen.findByRole("button", { name: /^LimMon Limits,.*switched off/ }));
  await userEvent.click(screen.getByRole("tab", { name: "Prompt" }));
  await userEvent.type(screen.getByRole("textbox", { name: /Goal/ }), " Brief.");
  await saveAndConfirm();
  await waitFor(() => expect(fetchMock.mock.calls.some(([, i]) => i?.method === "PUT")).toBe(true));
  expect(putBody(fetchMock).override.enabled).toBe(false);
});

test("a switched-off agent's card shows Off; the orchestrator has no switch", async () => {
  const off = { ...WRITABLE, nodes: WRITABLE.nodes.map((n) => (n.name === "limmon"
    ? { ...n, modified: true, override: { enabled: false } } : n)) };
  serve(off);
  await openSettings(/^Orchestrator,/);
  const card = screen.getByRole("button", { name: /^LimMon Limits,.*switched off/ });
  expect(card.className).toContain("off");
  expect(within(card).getByText("Off")).toBeTruthy();
  expect(screen.queryByRole("switch")).toBeNull();
  expect(screen.queryByRole("spinbutton")).toBeNull();
});

test("the evaluator's switch names what is lost; a read-only canvas disables it", async () => {
  serve({ ...WRITABLE, writable: false });
  await openSettings(/^Grounding evaluator,/);
  expect(screen.getByText("Answers will carry no independent grounding check.")).toBeTruthy();
  expect((screen.getByRole("switch", { name: "Enabled" }) as HTMLButtonElement).disabled).toBe(true);
});

test("history lists a settings-only difference, the evaluator included", () => {
  const changes = changesSince(CANVAS.nodes, { agents: { evaluator: { enabled: false }, limmon: { max_iters: 2 } } });
  expect(changes.map((c) => [c.agent, c.fields.map((f) => [f.field, f.then, f.now])])).toEqual([
    ["limmon", [["Max tool iterations", "2", "5"]]],
    ["evaluator", [["Enabled", "Off", "On"]]],
  ]);
});

test("the chip says when the grounding check was off, with or without edited agents", () => {
  render(<ConfigStamp id="s" stamp={{ revision: 9, edited_agents: [], evaluator_disabled: true }} />);
  const chip = screen.getByRole("note");
  expect(chip.textContent).toContain("Custom agent configuration · rev 9 · grounding check off");
  expect(document.getElementById("s-agents")!.textContent).toBe("The grounding evaluator is switched off.");
});
