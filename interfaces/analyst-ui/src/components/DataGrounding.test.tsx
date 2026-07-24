import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import { DataGrounding } from "./DataGrounding";

describe("DataGrounding overlay", () => {
  test("renders the grounding lifecycle layers and blocks", () => {
    render(<DataGrounding onClose={() => {}} />);
    // The stage ordinal now renders as a numbered step badge (1 → 4 lifecycle) beside the label.
    for (const title of ["Understand the question", "Get the data, tool-first",
                         "Reason over it exactly", "Answer with evidence"]) {
      expect(screen.getByText(title)).toBeTruthy();
    }
    const badges = Array.from(document.querySelectorAll(".arch-step-badge")).map((n) => n.textContent);
    expect(badges).toEqual(["1", "2", "3", "4"]);
    const labels = Array.from(document.querySelectorAll(".arch-node-label")).map((n) => n.textContent);
    for (const label of ["Resolve meaning first", "Tool-first, or nothing", "Exact math, never mental math",
                         "Provenance on every claim", "Honest limitations"]) {
      expect(labels).toContain(label);
    }
    // The north-star / fictional-data note is shown under the flow.
    expect(screen.getByText(/fictional demo data/i)).toBeTruthy();
  });

  test("hovering a block shows the mechanism detail and enforcement list", () => {
    render(<DataGrounding onClose={() => {}} />);
    fireEvent.mouseEnter(screen.getByRole("button", { name: /Tool-first, or nothing/ }));
    const panel = document.querySelector(".arch-detail") as HTMLElement;
    expect(within(panel).getByText(/Tool-first is runtime code, not just a prompt/i)).toBeTruthy();
    expect(within(panel).getByText(/ToolFirstGuard records only ok/i)).toBeTruthy();

    fireEvent.mouseEnter(screen.getByRole("button", { name: /Exact math/ }));
    expect(within(panel).getByText(/fixed whitelist/i)).toBeTruthy();
  });

  test("closes via the × button", async () => {
    const onClose = vi.fn();
    render(<DataGrounding onClose={onClose} />);
    await userEvent.click(screen.getByRole("button", { name: /Close data grounding/ }));
    expect(onClose).toHaveBeenCalled();
  });
});
