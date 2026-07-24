import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import { ThemeToggle } from "./ThemeToggle";

describe("ThemeToggle", () => {
  test("in dark theme it offers to switch to light and reports not-pressed", () => {
    render(<ThemeToggle theme="dark" onToggle={() => {}} />);
    const btn = screen.getByRole("button", { name: /switch to light theme/i });
    expect(btn.getAttribute("aria-pressed")).toBe("false");
  });

  test("in light theme it offers to switch to dark and reports pressed", () => {
    render(<ThemeToggle theme="light" onToggle={() => {}} />);
    const btn = screen.getByRole("button", { name: /switch to dark theme/i });
    expect(btn.getAttribute("aria-pressed")).toBe("true");
  });

  test("clicking invokes onToggle", async () => {
    const onToggle = vi.fn();
    render(<ThemeToggle theme="dark" onToggle={onToggle} />);
    await userEvent.click(screen.getByRole("button", { name: /switch to light theme/i }));
    expect(onToggle).toHaveBeenCalledTimes(1);
  });
});
