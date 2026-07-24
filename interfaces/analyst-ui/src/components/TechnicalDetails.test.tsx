import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import { TechnicalDetails } from "./TechnicalDetails";

describe("TechnicalDetails overlay", () => {
  test("renders the tech-stack flowchart layers and blocks", () => {
    render(<TechnicalDetails onClose={() => {}} />);
    for (const title of ["Interface", "API & orchestration", "Specialist sub-agents", "Tool gateway",
                         "Data & knowledge layer"]) {
      expect(screen.getByText(title)).toBeTruthy();
    }
    const labels = Array.from(document.querySelectorAll(".arch-node-label")).map((n) => n.textContent);
    for (const label of ["Chat UI", "Public API & Orchestrator", "Specialist sub-agents ×6",
                         "MCP Gateway", "Source systems ×5", "Atlas / Lineage", "Atlatica (knowledge)"]) {
      expect(labels).toContain(label);
    }
    // The cross-cutting platform note is shown under the flow.
    expect(screen.getByText(/chennai_platform package/i)).toBeTruthy();
  });

  test("hovering a block shows the tech details (frameworks/libraries) in the detail panel", () => {
    render(<TechnicalDetails onClose={() => {}} />);
    fireEvent.mouseEnter(screen.getByRole("button", { name: /MCP Gateway/ }));
    const panel = document.querySelector(".arch-detail") as HTMLElement;
    expect(within(panel).getByText(/only agent-facing adapter/i)).toBeTruthy();
    expect(within(panel).getByText(/Official `mcp` Python SDK/i)).toBeTruthy();

    fireEvent.mouseEnter(screen.getByRole("button", { name: /Atlatica/ }));
    expect(within(panel).getByText(/libSQL graph store/i)).toBeTruthy();
  });

  test("closes via the × button", async () => {
    const onClose = vi.fn();
    render(<TechnicalDetails onClose={onClose} />);
    await userEvent.click(screen.getByRole("button", { name: /Close technical details/ }));
    expect(onClose).toHaveBeenCalled();
  });
});
