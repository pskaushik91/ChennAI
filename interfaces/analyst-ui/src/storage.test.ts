import { beforeEach, expect, test } from "vitest";
import { KEYS, read, readJSON, remove, write } from "./storage";

beforeEach(() => localStorage.clear());

// Changing a value orphans every existing user's stored conversations, theme or sign-in flag.
test("storage key values never change", () => {
  expect(KEYS).toEqual({
    conversations: "chennai.conversations.v2",
    theme: "chennai.theme",
    session: "chennai.session.v1",
  });
});

test("readJSON falls back on absent or unparseable values", () => {
  expect(readJSON(localStorage, "k", [1])).toEqual([1]);
  localStorage.setItem("k", "{not json");
  expect(readJSON(localStorage, "k", [1])).toEqual([1]);
  write(localStorage, "k", "[2]");
  expect(readJSON(localStorage, "k", [1])).toEqual([2]);
});

test("helpers never throw when storage is unavailable", () => {
  const broken = {
    getItem: () => { throw new Error("blocked"); },
    setItem: () => { throw new Error("quota"); },
    removeItem: () => { throw new Error("blocked"); },
  } as unknown as Storage;
  expect(read(broken, "k")).toBe(null);
  expect(readJSON(broken, "k", "fb")).toBe("fb");
  expect(() => write(broken, "k", "v")).not.toThrow();
  expect(() => remove(broken, "k")).not.toThrow();
});
