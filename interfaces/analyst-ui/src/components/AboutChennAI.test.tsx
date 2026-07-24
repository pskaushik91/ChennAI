import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import { AboutChennAI } from "./AboutChennAI";

describe("AboutChennAI overlay", () => {
  test("renders the hero, the how-it-works steps, examples and trust principles", () => {
    render(<AboutChennAI onClose={() => {}} />);
    // Hero hook line.
    expect(screen.getByText(/Ask counterparty credit risk in plain English/i)).toBeTruthy();
    // Section headings.
    for (const title of ["How it works", "What you can ask", "Why you can trust it"]) {
      expect(screen.getByRole("heading", { name: title })).toBeTruthy();
    }
    // The four ordered steps.
    for (const step of ["You ask", "The orchestrator routes it", "Agents pull live data",
                        "You get a grounded answer"]) {
      expect(screen.getByText(step)).toBeTruthy();
    }
    // A representative example question and a trust principle.
    expect(screen.getByText(/Which counterparties are in breach/i)).toBeTruthy();
    expect(screen.getByText("Tool-first")).toBeTruthy();
    // Fictional-demo disclaimer.
    expect(screen.getByText(/invented\s+demo material/i)).toBeTruthy();
  });

  test("closes via the × button", async () => {
    const onClose = vi.fn();
    render(<AboutChennAI onClose={onClose} />);
    await userEvent.click(screen.getByRole("button", { name: /Close about ChennAI/ }));
    expect(onClose).toHaveBeenCalled();
  });
});
