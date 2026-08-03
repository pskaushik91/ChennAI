// Component tests for the per-agent model pane (P29): renders all 7 agents with their
// current models; selecting the non-default model updates the request map via onChange.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { ModelPane } from "./ModelPane";
import { MODEL_AGENTS } from "../types";

afterEach(cleanup);

test("renders the orchestrator + 6 specialists with their current models", () => {
  render(<ModelPane models={{}} onChange={() => {}} onClose={() => {}} />);
  expect(MODEL_AGENTS).toHaveLength(7);
  for (const agent of MODEL_AGENTS) {
    const group = screen.getByRole("radiogroup", { name: `Model for ${agent}` });
    expect(group).toBeTruthy();
  }
  // Default selection is the nano model everywhere; the label spells out the full model name.
  const nano = screen.getAllByRole("radio", { checked: true });
  expect(nano).toHaveLength(7);
  expect(nano.every((b) => b.getAttribute("data-model") === "gpt-5.4-nano")).toBe(true);
  expect(nano.every((b) => b.textContent === "GPT 5.4 nano")).toBe(true);
});

test("a per-agent override is reflected as the selected model", () => {
  render(
    <ModelPane models={{ "nse-stress": "gpt-5.6-luna" }} onChange={() => {}} onClose={() => {}} />,
  );
  const group = screen.getByRole("radiogroup", { name: "Model for nse-stress" });
  const selected = group.querySelector('[aria-checked="true"]');
  expect(selected?.getAttribute("data-model")).toBe("gpt-5.6-luna");
  expect(selected?.textContent).toBe("GPT 5.6 Luna");
});

test("selecting Luna fires onChange with the agent + allowed model", async () => {
  const onChange = vi.fn();
  render(<ModelPane models={{}} onChange={onChange} onClose={() => {}} />);
  const group = screen.getByRole("radiogroup", { name: "Model for limmon" });
  const luna = Array.from(group.querySelectorAll("button")).find(
    (b) => b.getAttribute("data-model") === "gpt-5.6-luna",
  );
  await userEvent.click(luna!);
  expect(onChange).toHaveBeenCalledWith("limmon", "gpt-5.6-luna");
});
