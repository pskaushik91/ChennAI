// Component tests for the System Architecture overlay: renders the layered flowchart, updates the
// live detail panel on hover/focus, and closes via the × button and Escape.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { SystemArchitecture } from "./SystemArchitecture";

afterEach(cleanup);

test("renders all five layers plus sub-agent, gateway, and source-system blocks", () => {
  render(<SystemArchitecture onClose={() => {}} />);
  // The flow starts at the Chat UI interface (the User block was removed).
  for (const title of ["Interface", "Orchestration", "Specialist sub-agents",
                       "Tool gateway", "Source systems"]) {
    expect(screen.getByText(title)).toBeTruthy();
  }
  expect(screen.queryByText("User")).toBeNull();
  // The six specialist sub-agents and six source systems are all present as blocks.
  const nodeLabels = Array.from(document.querySelectorAll(".arch-node-label")).map((n) => n.textContent);
  for (const label of ["Chat UI", "Orchestrator agent", "NSE / Stress", "LimMon Limits", "JIRA",
                       "Capital & RWA", "GSST / HVAR", "Release Notes", "MCP Gateway",
                       "MadRisk Credit", "Marina Data", "Atlas / Lineage", "JIRA / Confluence",
                       "Atlatica Retrieval"]) {
    expect(nodeLabels).toContain(label);
  }
});

test("hovering a sub-agent block shows its role and exact tools in the detail panel", async () => {
  render(<SystemArchitecture onClose={() => {}} />);
  const node = screen.getByRole("button", { name: /NSE . Stress/ });
  fireEvent.mouseEnter(node);
  const panel = document.querySelector(".arch-detail") as HTMLElement;
  expect(within(panel).getByText(/exposure & stress specialist/i)).toBeTruthy();
  expect(within(panel).getByText("credit_risk.get_nse")).toBeTruthy();
  expect(within(panel).getByText("stress.get_scenario")).toBeTruthy();
});

test("hovering the MCP gateway lists tools grouped by domain", () => {
  render(<SystemArchitecture onClose={() => {}} />);
  fireEvent.mouseEnter(screen.getByRole("button", { name: /MCP Gateway/ }));
  const panel = document.querySelector(".arch-detail") as HTMLElement;
  expect(within(panel).getByText("credit_risk (MadRisk Credit)")).toBeTruthy();
  expect(within(panel).getByText("get_nse")).toBeTruthy();
});

test("hovering a source system shows its exposed REST endpoints", () => {
  render(<SystemArchitecture onClose={() => {}} />);
  fireEvent.mouseEnter(screen.getByRole("button", { name: /MadRisk Credit/ }));
  const panel = document.querySelector(".arch-detail") as HTMLElement;
  expect(within(panel).getByText("GET /api/v1/nse")).toBeTruthy();
});

test("draws the dotted 'ingests' link from Atlas/Lineage to Atlatica", () => {
  render(<SystemArchitecture onClose={() => {}} />);
  expect(screen.getByText("ingests")).toBeTruthy();
  expect(document.querySelector(".arch-link-path")).toBeTruthy();
});

test("closes via the × button and Escape", async () => {
  const onClose = vi.fn();
  render(<SystemArchitecture onClose={onClose} />);
  await userEvent.click(screen.getByRole("button", { name: /Close system architecture/ }));
  expect(onClose).toHaveBeenCalledTimes(1);
  fireEvent.keyDown(window, { key: "Escape" });
  expect(onClose).toHaveBeenCalledTimes(2);
});
