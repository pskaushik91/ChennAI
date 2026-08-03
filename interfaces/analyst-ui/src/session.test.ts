// Unit tests for the demo sign-in gate's state (P48). Pure storage logic, no React.
import { afterEach, expect, test, vi } from "vitest";

import { DEMO_CREDENTIALS, SESSION_KEY, isAuthenticated, signIn, signOut } from "./session";

afterEach(() => {
  sessionStorage.clear(); // jsdom keeps sessionStorage across tests in a file
  vi.restoreAllMocks();
});

test("the documented demo credentials are accepted and mark the tab signed in", () => {
  expect(isAuthenticated()).toBe(false);
  expect(signIn(DEMO_CREDENTIALS.username, DEMO_CREDENTIALS.password)).toBe(true);
  expect(isAuthenticated()).toBe(true);
  expect(sessionStorage.getItem(SESSION_KEY)).toBe("1");
});

test("a wrong password is rejected and leaves the tab signed out", () => {
  expect(signIn("test", "nope")).toBe(false);
  expect(isAuthenticated()).toBe(false);
  expect(sessionStorage.getItem(SESSION_KEY)).toBe(null);
});

test("an unknown username is rejected", () => {
  expect(signIn("admin", "test")).toBe(false);
  expect(isAuthenticated()).toBe(false);
});

test("empty credentials are rejected (the gate is not bypassable by submitting nothing)", () => {
  expect(signIn("", "")).toBe(false);
  expect(isAuthenticated()).toBe(false);
});

test("signOut returns to the gate", () => {
  signIn("test", "test");
  signOut();
  expect(isAuthenticated()).toBe(false);
});

test("signOut does not clear conversations or theme (there is no per-user partition)", () => {
  localStorage.setItem("chennai.conversations.v2", "[]");
  localStorage.setItem("chennai.theme", "light");
  signIn("test", "test");
  signOut();
  expect(localStorage.getItem("chennai.conversations.v2")).toBe("[]");
  expect(localStorage.getItem("chennai.theme")).toBe("light");
});

test("blocked storage never throws — signIn still reports success, isAuthenticated reports false", () => {
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("storage disabled");
  });
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new Error("storage disabled");
  });
  expect(() => signIn("test", "test")).not.toThrow();
  expect(signIn("test", "test")).toBe(true);
  expect(isAuthenticated()).toBe(false);
  expect(() => signOut()).not.toThrow();
});
