// Agent Canvas revision history (P82, plan T3.2): list, differences, revert, empty history.
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import type { AgentCanvasResponse } from "../../types";
import { AgentCanvas } from "./AgentCanvas";
import { CANVAS } from "./fixture";
import { formatWhen } from "./history";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const limmon = CANVAS.nodes.find((n) => n.name === "limmon")!;
const goal = limmon.prompt_sections.find((s) => s.id === "goal")!;

// Now: LimMon has an edited goal, saved at revision 2. Revision 1 had a different one.
const NOW: AgentCanvasResponse = {
  ...CANVAS, writable: true, revision: 2,
  nodes: CANVAS.nodes.map((n) => (n.name === "limmon"
    ? { ...n, modified: true, override: { prompt: { sections: { goal: "Current goal." }, extra_instructions: [] } } } : n)),
};
const HISTORY = {
  current_revision: 2, correlation_id: "c-h",
  revisions: [
    { revision: 2, created_at: "2026-11-15T14:05:00+00:00", action: "save", agents_changed: ["limmon"] },
    { revision: 1, created_at: "2026-11-15T14:02:00+00:00", action: "save", agents_changed: ["limmon"] },
  ],
};
const REV1 = {
  info: HISTORY.revisions[1], correlation_id: "c-r",
  document: { agents: { limmon: { prompt: { sections: { goal: "Earlier goal." } } } } },
};

function serve(history: unknown = HISTORY, canvas: AgentCanvasResponse = NOW, adjusted: string[] = []) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const u = String(url);
    const body = init?.method === "POST" ? { ...canvas, revision: 3, adjusted_agents: adjusted }
      : u.endsWith("/history") ? history
      : u.endsWith("/history/1") ? REV1
      : u.endsWith("/history/2") ? { ...REV1, info: HISTORY.revisions[0],
                                      document: { agents: { limmon: NOW.nodes.find((n) => n.name === "limmon")!.override } } }
      : canvas;
    return { ok: true, status: 200, json: async () => body };
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function openHistory() {
  render(<AgentCanvas onClose={() => {}} />);
  await userEvent.click(await screen.findByRole("button", { name: "History" }));
  return screen.findByRole("list", { name: "Revisions" });
}

test("formatWhen is UTC, whatever the machine's timezone", () => {
  expect(formatWhen("2026-11-15T14:02:00+00:00")).toBe("15 Nov 2026 14:02 UTC");
  expect(formatWhen("2026-11-15T23:30:00-02:00")).toBe("16 Nov 2026 01:30 UTC");
});

test("the list shows every revision, newest first, with the current one marked", async () => {
  serve();
  const list = await openHistory();
  const items = within(list).getAllByRole("button");
  expect(items.map((b) => b.textContent)).toEqual([
    `Rev 2 · 15 Nov 2026 14:05 UTC · Saved · ${limmon.label}Current`,
    `Rev 1 · 15 Nov 2026 14:02 UTC · Saved · ${limmon.label}`,
  ]);
});

test("selecting a revision shows each changed field, then and now", async () => {
  serve();
  const list = await openHistory();
  await userEvent.click(within(list).getByRole("button", { name: /^Rev 1/ }));
  const changes = await screen.findByRole("region", { name: `${limmon.label} changes` });
  expect(within(changes).getByText(goal.label)).toBeTruthy();
  expect(within(changes).getByText("At revision 1")).toBeTruthy();
  expect(within(changes).getByText("Earlier goal.")).toBeTruthy();
  expect(within(changes).getByText("Current goal.")).toBeTruthy();
  expect(screen.queryByRole("region", { name: /Orchestrator changes/ })).toBeNull();
});

test("the current revision has nothing to revert", async () => {
  serve();
  const list = await openHistory();
  await userEvent.click(within(list).getByRole("button", { name: /^Rev 2/ }));
  expect(await screen.findByText("Revision 2 matches the current configuration.")).toBeTruthy();
  expect((screen.getByRole("button", { name: "Revert to this revision" }) as HTMLButtonElement).disabled)
    .toBe(true);
});

test("revert confirms, then posts the chosen revision with the current one", async () => {
  const fetchMock = serve();
  const list = await openHistory();
  await userEvent.click(within(list).getByRole("button", { name: /^Rev 1/ }));
  await userEvent.click(await screen.findByRole("button", { name: "Revert to this revision" }));
  const dialog = screen.getByRole("alertdialog", { name: "Revert to revision 1?" });
  expect(document.activeElement?.textContent).toBe("Cancel");
  await userEvent.click(within(dialog).getByRole("button", { name: "Revert for everyone" }));
  const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST")!;
  expect(String(post[0])).toMatch(/\/api\/v1\/agents\/revert$/);
  expect(JSON.parse(String(post[1]?.body))).toEqual({ revision: 1, expected_revision: 2 });
});

test("a revert that trimmed old edits names the agents", async () => {
  serve(HISTORY, NOW, ["limmon"]);
  const list = await openHistory();
  await userEvent.click(within(list).getByRole("button", { name: /^Rev 1/ }));
  await userEvent.click(await screen.findByRole("button", { name: "Revert to this revision" }));
  await userEvent.click(screen.getByRole("button", { name: "Revert for everyone" }));
  expect((await screen.findByRole("alert")).textContent).toMatch(new RegExp(`left out for: ${limmon.label}\\.$`));
});

test("a read-only canvas lists history but cannot revert", async () => {
  serve(HISTORY, { ...NOW, writable: false });
  const list = await openHistory();
  await userEvent.click(within(list).getByRole("button", { name: /^Rev 1/ }));
  expect((await screen.findByRole("button", { name: "Revert to this revision" }) as HTMLButtonElement)
    .disabled).toBe(true);
});

test("an empty history says so", async () => {
  serve({ current_revision: 0, revisions: [], correlation_id: "c-e" }, CANVAS);
  render(<AgentCanvas onClose={() => {}} />);
  await userEvent.click(await screen.findByRole("button", { name: "History" }));
  expect(await screen.findByText("No saved changes yet.")).toBeTruthy();
});

test("selecting an agent leaves the history for the inspector", async () => {
  serve();
  await openHistory();
  await userEvent.click(screen.getByRole("button", { name: new RegExp(`^${limmon.label},`) }));
  expect(screen.queryByRole("complementary", { name: "Revision history" })).toBeNull();
  expect(screen.getByRole("complementary", { name: `${limmon.label} details` })).toBeTruthy();
});
