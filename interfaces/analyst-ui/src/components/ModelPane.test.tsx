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

// P59 — the grounding evaluator is listed so the user can see every model in play, but it is
// deliberately NOT selectable: it runs on a separate provider so no model audits its own answer.
test("lists the grounding evaluator's model, read-only", () => {
  render(
    <ModelPane
      models={{}}
      onChange={() => {}}
      onClose={() => {}}
      modelsInfo={{
        selectable: ["gpt-5.4-nano", "gpt-5.6-luna"],
        evaluator_enabled: true,
        evaluator_model: "z-ai/glm-5.3-flash",
      }}
    />,
  );
  expect(screen.getByText("Grounding evaluator")).toBeTruthy();
  expect(screen.getByText("glm-5.3-flash")).toBeTruthy();
  expect(screen.getByText(/not selectable/i)).toBeTruthy();
  // No radio buttons for it — the row is a value, not a choice.
  expect(document.querySelectorAll('[data-agent="evaluator"] button')).toHaveLength(0);
});

test("says so plainly when no evaluator is configured", () => {
  render(<ModelPane models={{}} onChange={() => {}} onClose={() => {}} modelsInfo={null} />);
  expect(screen.getByText("not configured")).toBeTruthy();
});

// P61 — the authoritative model list is config/models.toml, served by GET /api/v1/models. The pane
// renders what the server sends so the two cannot drift; the TS constant is only a fallback.
test("renders the model choices the server supplies, not a hard-coded list", async () => {
  render(
    <ModelPane
      models={{}}
      onChange={() => {}}
      onClose={() => {}}
      modelsInfo={{
        selectable: ["gpt-5.4-nano", "gpt-9.9-future"],
        evaluator_enabled: true,
        evaluator_model: "z-ai/glm-5.3-flash",
      }}
    />,
  );
  // A model that appears in no TypeScript constant still renders.
  expect(screen.getAllByText("GPT 9.9-future").length).toBeGreaterThan(0);
  expect(document.querySelectorAll('[data-model="gpt-9.9-future"]').length).toBeGreaterThan(0);
});

test("falls back to the bundled list when the server call failed", () => {
  render(<ModelPane models={{}} onChange={() => {}} onClose={() => {}} modelsInfo={null} />);
  expect(document.querySelectorAll('[data-model="gpt-5.4-nano"]').length).toBeGreaterThan(0);
});
