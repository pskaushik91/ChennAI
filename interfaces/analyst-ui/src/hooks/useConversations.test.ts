// The conversations hook: legacy storage still loads, ids are stable, the sidebar is never empty.
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

vi.mock("../api", () => ({ deleteConversation: vi.fn(async () => {}) }));

import { KEYS } from "../storage";
import { DEFAULT_TITLE, useConversations } from "./useConversations";

beforeEach(() => localStorage.clear());
afterEach(() => vi.clearAllMocks());

test("conversations stored before message ids existed still load, and gain ids", () => {
  localStorage.setItem(KEYS.conversations, JSON.stringify([{
    id: "c1", title: "Old chat", createdAt: 1,
    messages: [{ kind: "user", text: "hi" }, { kind: "pending" }, { kind: "error", text: "x" }],
  }]));
  const { result } = renderHook(() => useConversations());
  const msgs = result.current.active.messages;
  expect(result.current.active.title).toBe("Old chat");
  expect(msgs.map((m) => m.kind)).toEqual(["user"]); // transient placeholders are dropped
  expect(typeof msgs[0].id).toBe("string");
});

test("an unreadable store starts one fresh conversation", () => {
  localStorage.setItem(KEYS.conversations, "{not json");
  const { result } = renderHook(() => useConversations());
  expect(result.current.conversations).toHaveLength(1);
  expect(result.current.active.title).toBe(DEFAULT_TITLE);
});

test("only durable turns are persisted", () => {
  const { result } = renderHook(() => useConversations());
  act(() => result.current.updateActive(() => [
    { id: "u", kind: "user", text: "q" }, { id: "p", kind: "pending" },
  ]));
  const stored = JSON.parse(localStorage.getItem(KEYS.conversations) ?? "[]");
  expect(stored[0].messages).toEqual([{ id: "u", kind: "user", text: "q" }]);
});

test("removing the last conversation leaves exactly one fresh one and says so", () => {
  const { result } = renderHook(() => useConversations());
  const only = result.current.active.id;
  let replaced = false;
  act(() => { replaced = result.current.remove(only); });
  expect(replaced).toBe(true);
  expect(result.current.conversations).toHaveLength(1);
  expect(result.current.active.id).not.toBe(only);
});

test("removing a background conversation keeps the user where they are", () => {
  const { result } = renderHook(() => useConversations());
  const first = result.current.active.id;
  act(() => { result.current.create(); });
  const viewing = result.current.active.id;
  let replaced = true;
  act(() => { replaced = result.current.remove(first); });
  expect(replaced).toBe(false);
  expect(result.current.active.id).toBe(viewing);
});
