// Agent Canvas editing (P81, plan T2.5): drafts, limits, the save round trip, 409, read-only, close.
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import type { AgentCanvasResponse } from "../../types";
import { AgentCanvas } from "./AgentCanvas";
import { CANVAS } from "./fixture";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const WRITABLE: AgentCanvasResponse = { ...CANVAS, writable: true, revision: 3 };

type Handler = (url: string, init?: RequestInit) => { status: number; body: unknown };

function serve(handler: Handler) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const { status, body } = handler(String(url), init);
    return { ok: status >= 200 && status < 300, status, json: async () => body };
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function openLimMonPrompt(canvas: AgentCanvasResponse = WRITABLE, onClose = () => {}) {
  const fetchMock = serve((_url, init) => (init?.method ? { status: 500, body: {} } : { status: 200, body: canvas }));
  render(<AgentCanvas onClose={onClose} />);
  await userEvent.click(await screen.findByRole("button", { name: /^LimMon Limits,/ }));
  await userEvent.click(screen.getByRole("tab", { name: "Prompt" }));
  return fetchMock;
}

test("editing a section marks the agent unsaved and offers Save", async () => {
  await openLimMonPrompt();
  const goal = screen.getByRole("textbox", { name: /Goal/ });
  await userEvent.type(goal, " Keep it short.");
  expect(screen.getByRole("region", { name: "Unsaved changes" })).toBeTruthy();
  expect((screen.getByRole("button", { name: "Save for everyone" }) as HTMLButtonElement).disabled).toBe(false);
  expect(screen.getByRole("button", { name: /^LimMon Limits,.*unsaved changes$/ })).toBeTruthy();
});

test("an over-limit section blocks Save and says why", async () => {
  await openLimMonPrompt();
  const role = screen.getByRole("textbox", { name: /Role/ });
  await userEvent.clear(role);
  await userEvent.click(role);
  await userEvent.paste("r".repeat(201));
  expect(screen.getByText(/1 over the limit/)).toBeTruthy();
  expect(screen.getByText("Role is over its 200-character limit.")).toBeTruthy();
  expect((screen.getByRole("button", { name: "Save for everyone" }) as HTMLButtonElement).disabled).toBe(true);
});

test("Save confirms, then sends the sparse override with the current revision", async () => {
  const saved = { ...WRITABLE, revision: 4 };
  const fetchMock = serve((_url, init) => (init?.method === "PUT" ? { status: 200, body: saved }
                                                                   : { status: 200, body: WRITABLE }));
  render(<AgentCanvas onClose={() => {}} />);
  await userEvent.click(await screen.findByRole("button", { name: /^LimMon Limits,/ }));
  await userEvent.click(screen.getByRole("tab", { name: "Prompt" }));
  const goal = screen.getByRole("textbox", { name: /Goal/ });
  await userEvent.clear(goal);
  await userEvent.type(goal, "A new goal.");
  await userEvent.click(screen.getByRole("button", { name: "Save for everyone" }));
  const dialog = screen.getByRole("alertdialog");
  expect(dialog.textContent).toContain("This changes how LimMon Limits answers for every user.");
  expect(document.activeElement).toBe(within(dialog).getByRole("button", { name: "Cancel" }));
  await userEvent.click(within(dialog).getByRole("button", { name: "Save for everyone" }));
  await waitFor(() => expect(fetchMock.mock.calls.some(([, i]) => i?.method === "PUT")).toBe(true));
  const [url, init] = fetchMock.mock.calls.find(([, i]) => i?.method === "PUT")!;
  expect(String(url)).toContain("/api/v1/agents/limmon");
  expect(JSON.parse(String(init!.body))).toEqual({
    expected_revision: 3,
    override: { model: null, prompt: { sections: { goal: "A new goal." }, extra_instructions: [] },
                max_iters: null, enabled: null },
  });
  await waitFor(() => expect(screen.queryByRole("region", { name: "Unsaved changes" })).toBeNull());
});

test("a 409 keeps the draft and says someone else saved first", async () => {
  serve((_url, init) => (init?.method === "PUT"
    ? { status: 409, body: { error: { code: "CONFLICT", message: "x" } } }
    : { status: 200, body: WRITABLE }));
  render(<AgentCanvas onClose={() => {}} />);
  await userEvent.click(await screen.findByRole("button", { name: /^LimMon Limits,/ }));
  await userEvent.click(screen.getByRole("tab", { name: "Prompt" }));
  await userEvent.type(screen.getByRole("textbox", { name: /Goal/ }), " More.");
  await userEvent.click(screen.getByRole("button", { name: "Save for everyone" }));
  await userEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Save for everyone" }));
  expect(await screen.findByText("Someone else saved first. Review and save again.")).toBeTruthy();
  expect((screen.getByRole("textbox", { name: /Goal/ }) as HTMLTextAreaElement).value).toContain("More.");
  expect(screen.getByRole("region", { name: "Unsaved changes" })).toBeTruthy();
});

test("Discard restores the saved text", async () => {
  await openLimMonPrompt();
  const goal = screen.getByRole("textbox", { name: /Goal/ }) as HTMLTextAreaElement;
  const before = goal.value;
  await userEvent.type(goal, " extra");
  await userEvent.click(screen.getByRole("button", { name: "Discard" }));
  expect((screen.getByRole("textbox", { name: /Goal/ }) as HTMLTextAreaElement).value).toBe(before);
  expect(screen.queryByRole("region", { name: "Unsaved changes" })).toBeNull();
});

test("read-only mode disables every input and says why", async () => {
  await openLimMonPrompt(CANVAS);
  expect(screen.getByText("Editing is switched off for this deployment.")).toBeTruthy();
  expect((screen.getByRole("textbox", { name: /Goal/ }) as HTMLTextAreaElement).disabled).toBe(true);
  await userEvent.click(screen.getByRole("tab", { name: "Model" }));
  expect(screen.getAllByRole("radio").every((r) => (r as HTMLInputElement).disabled)).toBe(true);
});

test("closing with an unsaved draft asks first, and Cancel keeps the canvas", async () => {
  const onClose = vi.fn();
  await openLimMonPrompt(WRITABLE, onClose);
  await userEvent.type(screen.getByRole("textbox", { name: /Goal/ }), " x");
  await userEvent.click(screen.getByRole("button", { name: "Close agent canvas" }));
  const dialog = screen.getByRole("alertdialog");
  expect(dialog.textContent).toContain("LimMon Limits");
  await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
  expect(onClose).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Close agent canvas" }));
  await userEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Discard and close" }));
  expect(onClose).toHaveBeenCalledTimes(1);
});

test("picking a model marks the agent unsaved; the default model is marked", async () => {
  await openLimMonPrompt();
  await userEvent.click(screen.getByRole("tab", { name: "Model" }));
  const beta = screen.getByRole("radio", { name: /model-beta/ });
  expect(screen.getByRole("radio", { name: /model-alpha.*Default/ })).toBeTruthy();
  await userEvent.click(beta);
  expect(screen.getByRole("region", { name: "Unsaved changes" })).toBeTruthy();
});

test("added instructions stop at the limit", async () => {
  await openLimMonPrompt();
  const add = screen.getByRole("button", { name: "Add instruction" }) as HTMLButtonElement;
  for (let i = 0; i < 5; i++) await userEvent.click(add);
  expect(screen.getAllByRole("textbox", { name: /Added instruction/ })).toHaveLength(5);
  expect(add.disabled).toBe(true);
});

test("a saved model the allowlist dropped is not re-sent with a later edit", async () => {
  // The agent already runs on its default (the API ignores the stale model); re-sending it would
  // make every later save of this agent a 422 until the user re-picked a model.
  const stale: AgentCanvasResponse = {
    ...WRITABLE,
    nodes: WRITABLE.nodes.map((n) => (n.name === "limmon"
      ? { ...n, modified: true, override: { model: "model-retired" } } : n)),
  };
  const fetchMock = serve((_url, init) => (init?.method === "PUT" ? { status: 200, body: WRITABLE }
                                                                   : { status: 200, body: stale }));
  render(<AgentCanvas onClose={() => {}} />);
  await userEvent.click(await screen.findByRole("button", { name: /^LimMon Limits,/ }));
  expect(screen.getByText(/is no longer allowed/)).toBeTruthy();
  await userEvent.click(screen.getByRole("tab", { name: "Prompt" }));
  await userEvent.type(screen.getByRole("textbox", { name: /Goal/ }), " Keep it short.");
  await userEvent.click(screen.getByRole("button", { name: "Save for everyone" }));
  await userEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Save for everyone" }));
  await waitFor(() => expect(fetchMock.mock.calls.some(([, i]) => i?.method === "PUT")).toBe(true));
  const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === "PUT")!;
  expect(JSON.parse(String(init!.body)).override.model).toBeNull();
});
