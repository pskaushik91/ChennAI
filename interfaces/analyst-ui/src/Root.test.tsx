// Gate tests for Root (P48): which side of the demo sign-in gate renders, and the theme effect.
//
// `App` is mocked: it cannot render under jsdom, whose element stubs implement neither
// `scrollTo` nor `scrollIntoView` — both of which App's scroll effect calls on mount. That is why
// no App.test.tsx exists; the authenticated chat surface is Playwright's job.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

vi.mock("./App", () => ({
  App: ({ onSignOut, theme }: { onSignOut: () => void; theme: string }) => (
    <div>
      <span data-testid="chat-stub">chat ({theme})</span>
      <button onClick={onSignOut}>Sign out</button>
    </div>
  ),
}));

import { Root } from "./Root";
import { SESSION_KEY } from "./session";

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  localStorage.clear();
});

test("the gate blocks the chat until valid credentials are given", () => {
  render(<Root />);
  expect(screen.getByLabelText("Username")).toBeTruthy();
  expect(screen.queryByTestId("chat-stub")).toBe(null);
});

test("signing in reveals the chat and marks the tab signed in", async () => {
  render(<Root />);
  await userEvent.type(screen.getByLabelText("Username"), "test");
  await userEvent.type(screen.getByLabelText("Password"), "test{Enter}");
  expect(screen.getByTestId("chat-stub")).toBeTruthy();
  expect(sessionStorage.getItem(SESSION_KEY)).toBe("1");
});

test("bad credentials keep the gate up", async () => {
  render(<Root />);
  await userEvent.type(screen.getByLabelText("Username"), "test");
  await userEvent.type(screen.getByLabelText("Password"), "wrong{Enter}");
  expect(screen.queryByTestId("chat-stub")).toBe(null);
  expect(screen.getByRole("alert")).toBeTruthy();
});

test("an already-signed-in tab goes straight to the chat", () => {
  sessionStorage.setItem(SESSION_KEY, "1");
  render(<Root />);
  expect(screen.getByTestId("chat-stub")).toBeTruthy();
});

test("signing out returns to the gate and clears the flag", async () => {
  sessionStorage.setItem(SESSION_KEY, "1");
  render(<Root />);
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(screen.getByLabelText("Username")).toBeTruthy();
  expect(sessionStorage.getItem(SESSION_KEY)).toBe(null);
});

test("theme is applied on the gate itself, before any sign-in (P48)", () => {
  localStorage.setItem("chennai.theme", "light");
  render(<Root />);
  // The whole reason theme ownership moved out of App: the landing page must be theme-correct.
  expect(document.documentElement.getAttribute("data-theme")).toBe("light");
  expect(screen.queryByTestId("chat-stub")).toBe(null);
});

test("theme defaults to dark and is passed down to the chat", () => {
  sessionStorage.setItem(SESSION_KEY, "1");
  render(<Root />);
  expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  expect(screen.getByTestId("chat-stub").textContent).toContain("dark");
});
