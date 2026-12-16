// Agent Canvas (Phase 1, read-only): tree, inspector tabs, error state, no secrets rendered.
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { AgentCanvas } from "./AgentCanvas";
import { CANVAS } from "./fixture";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function serve(body: unknown, ok = true, status = 200) {
  const fetchMock = vi.fn().mockResolvedValue({ ok, status, json: async () => body });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function openCanvas() {
  serve(CANVAS);
  render(<AgentCanvas onClose={() => {}} />);
  return screen.findByRole("list", { name: "Agent hierarchy" });
}

test("renders all eight agents as toggle buttons named by label, kind and model", async () => {
  const tree = await openCanvas();
  const nodes = within(tree).getAllByRole("button");
  expect(nodes).toHaveLength(8);
  expect(nodes.every((b) => b.getAttribute("aria-pressed") === "false")).toBe(true);
  expect(screen.getByRole("button", { name: "LimMon Limits, Specialist, model model-alpha" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Grounding evaluator, Evaluator, model audit-model" })).toBeTruthy();
});

test("clicking a node selects it and shows its inspector", async () => {
  await openCanvas();
  const limmon = screen.getByRole("button", { name: /^LimMon Limits,/ });
  await userEvent.click(limmon);
  expect(limmon.getAttribute("aria-pressed")).toBe("true");
  const inspector = screen.getByRole("complementary", { name: "LimMon Limits details" });
  expect(within(inspector).getByText("LimMon Limits questions")).toBeTruthy();
});

test("arrow keys move between tabs, and the Tools tab lists the agent's tools", async () => {
  await openCanvas();
  await userEvent.click(screen.getByRole("button", { name: /^LimMon Limits,/ }));
  const modelTab = screen.getByRole("tab", { name: "Model" });
  expect(modelTab.getAttribute("aria-selected")).toBe("true");
  modelTab.focus();
  await userEvent.keyboard("{ArrowRight}");
  expect(screen.getByRole("tab", { name: "Prompt" }).getAttribute("aria-selected")).toBe("true");
  expect(screen.getByText("Platform guardrails — always applied")).toBeTruthy();
  await userEvent.keyboard("{ArrowRight}");
  const toolsTab = screen.getByRole("tab", { name: "Tools" });
  expect(toolsTab.getAttribute("aria-selected")).toBe("true");
  expect(document.activeElement).toBe(toolsTab);
  expect(screen.getByText("limits.get_breaches")).toBeTruthy();
  expect(screen.getByText("Read-only: tool access is fixed by the platform.")).toBeTruthy();
  await userEvent.keyboard("{End}");
  expect(screen.getByRole("tab", { name: "Settings" }).getAttribute("aria-selected")).toBe("true");
});

test("the evaluator's model tab says it is view only", async () => {
  await openCanvas();
  await userEvent.click(screen.getByRole("button", { name: /^Grounding evaluator,/ }));
  expect(screen.getByText(/View only — the evaluator runs on its own provider/)).toBeTruthy();
});

test("an unavailable API shows the error and a Retry that reloads", async () => {
  const envelope = { error: { code: "UPSTREAM_UNAVAILABLE", message: "The agent configuration is unavailable." } };
  const fetchMock = vi.fn()
    .mockResolvedValueOnce({ ok: false, status: 503, json: async () => envelope })
    .mockResolvedValue({ ok: true, status: 200, json: async () => CANVAS });
  vi.stubGlobal("fetch", fetchMock);
  render(<AgentCanvas onClose={() => {}} />);
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("The agent configuration is unavailable.");
  await userEvent.click(within(alert).getByRole("button", { name: "Retry" }));
  await screen.findByRole("list", { name: "Agent hierarchy" });
  expect(fetchMock).toHaveBeenCalledTimes(2);
});

test("shows a loading state, never a blank modal", () => {
  vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));
  render(<AgentCanvas onClose={() => {}} />);
  expect(screen.getByRole("status").textContent).toBe("Loading agents…");
});

test("Escape closes the canvas", async () => {
  serve(CANVAS);
  const onClose = vi.fn();
  render(<AgentCanvas onClose={onClose} />);
  await screen.findByRole("list", { name: "Agent hierarchy" });
  await userEvent.keyboard("{Escape}");
  expect(onClose).toHaveBeenCalled();
});

test("renders no key, API-key wording or base URL in any tab", async () => {
  await openCanvas();
  const pattern = /sk-|api[_-]?key|base_url/i;
  for (const node of CANVAS.nodes) {
    await userEvent.click(screen.getByRole("button", { name: new RegExp(`^${node.label.replace(/[/&]/g, ".")},`) }));
    for (const tab of ["Model", "Prompt", "Tools", "Settings"]) {
      await userEvent.click(screen.getByRole("tab", { name: tab }));
      await waitFor(() => expect(document.body.textContent ?? "").not.toMatch(pattern));
    }
  }
});
