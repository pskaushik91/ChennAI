import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import { AboutHub } from "./AboutHub";

describe("AboutHub tabbed window", () => {
  test("renders the four tabs with About selected by default", () => {
    render(<AboutHub onClose={() => {}} />);
    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual([
      "About ChennAI", "System Architecture", "Data Grounding", "Tech Stack",
    ]);
    // About tab selected + its hero content shown.
    expect(screen.getByRole("tab", { name: "About ChennAI" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByText(/Ask counterparty credit risk in plain English/i)).toBeTruthy();
  });

  test("clicking a tab swaps in that overlay's content", async () => {
    render(<AboutHub onClose={() => {}} />);

    // System Architecture → the flowchart layer titles appear.
    await userEvent.click(screen.getByRole("tab", { name: "System Architecture" }));
    const panel = screen.getByRole("tabpanel");
    expect(within(panel).getByText(/^Interface$/)).toBeTruthy();
    expect(within(panel).getByText(/^Source systems$/)).toBeTruthy();

    // Data Grounding → its lifecycle content appears.
    await userEvent.click(screen.getByRole("tab", { name: "Data Grounding" }));
    expect(within(screen.getByRole("tabpanel")).getByText(/Tool-first, or nothing/)).toBeTruthy();

    // Tech Stack → its blocks appear.
    await userEvent.click(screen.getByRole("tab", { name: "Tech Stack" }));
    expect(within(screen.getByRole("tabpanel")).getByText(/chennai_platform package/i)).toBeTruthy();
  });

  test("arrow keys move the active tab (automatic activation)", () => {
    render(<AboutHub onClose={() => {}} />);
    const about = screen.getByRole("tab", { name: "About ChennAI" });
    about.focus();
    fireEvent.keyDown(about, { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: "System Architecture" }).getAttribute("aria-selected")).toBe("true");
  });

  test("closes via the × button and Escape", async () => {
    const onClose = vi.fn();
    render(<AboutHub onClose={onClose} />);
    await userEvent.click(screen.getByRole("button", { name: /Close about ChennAI/ }));
    expect(onClose).toHaveBeenCalledTimes(1);
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(2);
  });
});

// P58-P61 — the grounding audit is a headline feature, so every tab that describes how ChennAI
// works must mention it. These assert presence per tab, not wording, so copy can be edited freely.
describe("the grounding audit appears in every relevant tab", () => {
  async function openTab(name: RegExp) {
    render(<AboutHub onClose={() => {}} />);
    await userEvent.click(screen.getByRole("tab", { name }));
  }

  test("About ChennAI — as a step in the flow and a reason to trust it", async () => {
    render(<AboutHub onClose={() => {}} />);
    expect(screen.getByText("The work is checked")).toBeTruthy();
    expect(screen.getByText("Independently checked")).toBeTruthy();
  });

  test("System Architecture — as a block in the orchestration layer", async () => {
    await openTab(/System Architecture/i);
    expect(screen.getAllByText("Grounding evaluator").length).toBeGreaterThan(0);
  });

  test("Data Grounding — in the 'answer with evidence' stage", async () => {
    await openTab(/Data Grounding/i);
    expect(screen.getAllByText("Checked before you see it").length).toBeGreaterThan(0);
  });

  test("Tech Stack — with the second-provider detail", async () => {
    await openTab(/Tech Stack/i);
    expect(screen.getAllByText("Grounding evaluator").length).toBeGreaterThan(0);
    expect(screen.getAllByText("second provider").length).toBeGreaterThan(0);
  });
});
