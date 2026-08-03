// Component tests for the demo sign-in landing page (P48).
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { LoginScreen } from "./LoginScreen";

afterEach(cleanup);

test("both fields are reachable by their accessible label", () => {
  render(<LoginScreen onSubmit={() => true} />);
  expect(screen.getByLabelText("Username")).toBeTruthy();
  expect(screen.getByLabelText("Password")).toBeTruthy();
});

test("the password field masks input", () => {
  render(<LoginScreen onSubmit={() => true} />);
  expect(screen.getByLabelText("Password").getAttribute("type")).toBe("password");
});

test("submitting passes the typed credentials through", async () => {
  const onSubmit = vi.fn().mockReturnValue(true);
  render(<LoginScreen onSubmit={onSubmit} />);
  await userEvent.type(screen.getByLabelText("Username"), "test");
  await userEvent.type(screen.getByLabelText("Password"), "test");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(onSubmit).toHaveBeenCalledWith("test", "test");
});

test("Enter in the password field submits (keyboard-only path)", async () => {
  const onSubmit = vi.fn().mockReturnValue(true);
  render(<LoginScreen onSubmit={onSubmit} />);
  await userEvent.type(screen.getByLabelText("Username"), "test");
  await userEvent.type(screen.getByLabelText("Password"), "test{Enter}");
  expect(onSubmit).toHaveBeenCalledWith("test", "test");
});

test("no error is announced before a failed attempt", () => {
  render(<LoginScreen onSubmit={() => true} />);
  // An always-present empty live region is a screen-reader and axe failure.
  expect(screen.queryByRole("alert")).toBe(null);
});

test("a rejected attempt announces an error and clears only the password", async () => {
  render(<LoginScreen onSubmit={() => false} />);
  await userEvent.type(screen.getByLabelText("Username"), "test");
  await userEvent.type(screen.getByLabelText("Password"), "wrong{Enter}");
  const alert = screen.getByRole("alert");
  expect(alert.textContent).toContain("Incorrect username or password");
  expect((screen.getByLabelText("Password") as HTMLInputElement).value).toBe("");
  expect((screen.getByLabelText("Username") as HTMLInputElement).value).toBe("test");
});

test("the demo credentials are not rendered anywhere on the page (P48)", () => {
  // A product decision: they live in the README, not on the screen. Asserted so a later edit
  // cannot quietly put them back.
  render(<LoginScreen onSubmit={() => true} />);
  const card = document.querySelector(".login-card");
  expect(card?.textContent).not.toContain("test / test");
  // No input is pre-filled either.
  expect((screen.getByLabelText("Username") as HTMLInputElement).value).toBe("");
  expect((screen.getByLabelText("Password") as HTMLInputElement).value).toBe("");
});

test("the page carries no explanatory demo-gate note (P48 product decision)", () => {
  // Kept deliberately bare. That the gate is cosmetic is recorded in README.md,
  // interfaces/CLAUDE.md req 12 and P48 — not on screen.
  render(<LoginScreen onSubmit={() => true} />);
  expect(document.querySelector(".login-note")).toBe(null);
});

test("the fictional-demo disclaimer is present on the landing page too", () => {
  render(<LoginScreen onSubmit={() => true} />);
  expect(document.querySelector(".disclaimer")?.textContent).toContain("Fictional demo");
});
