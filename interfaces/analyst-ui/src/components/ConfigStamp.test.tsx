import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import type { ChatResponse } from "../types";
import { AssistantBubble } from "./AssistantBubble";
import { ConfigStamp } from "./ConfigStamp";

afterEach(cleanup);

const BASE: ChatResponse = {
  message_markdown: "Hello.", correlation_id: "c", provenance: [], source_systems: [],
  tools_used: [], warnings: [], limitations: [], tool_calls: [], agents_consulted: [],
};

test("renders the revision and lists the edited agents' labels in its description", () => {
  render(<ConfigStamp id="s" stamp={{ revision: 7, edited_agents: ["orchestrator", "limmon"], evaluator_disabled: false }} />);
  const chip = screen.getByRole("note");
  expect(chip.textContent).toContain("Custom agent configuration · rev 7");
  const description = document.getElementById(chip.getAttribute("aria-describedby")!)!;
  expect(description.textContent).toBe("Edited agents: Orchestrator, LimMon Limits.");
});

test("an answer with a stamp shows the chip; one without does not", () => {
  const { unmount } = render(<AssistantBubble response={{ ...BASE, agent_config: {
    revision: 2, edited_agents: ["jira"], evaluator_disabled: false } }} />);
  expect(screen.getByText(/Custom agent configuration · rev 2/)).toBeTruthy();
  unmount();
  render(<AssistantBubble response={BASE} />);
  expect(screen.queryByText(/Custom agent configuration/)).toBeNull();
});

test("the chip never names a model", () => {
  render(<ConfigStamp id="s" stamp={{ revision: 1, edited_agents: ["limmon"], evaluator_disabled: false }} />);
  expect(document.body.textContent).not.toMatch(/gpt|model-/i);
});
