// The chat-stream hook: a turn's messages get distinct stable ids; Stop drops only the placeholder.
import { act, renderHook } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";

const sendChatStream = vi.fn();
vi.mock("../api", () => ({
  deleteConversation: vi.fn(async () => {}),
  sendChatStream: (...args: unknown[]) => sendChatStream(...args),
}));

import type { ChatResponse } from "../types";
import { useChatStream } from "./useChatStream";
import { useConversations } from "./useConversations";

const RESPONSE = { message_markdown: "answer" } as ChatResponse;

function setup() {
  return renderHook(() => {
    const conv = useConversations();
    return { conv, chat: useChatStream(conv, {}) };
  });
}

beforeEach(() => {
  localStorage.clear();
  sendChatStream.mockReset();
});

test("an answered turn is a user message then an answer, each with its own id", async () => {
  sendChatStream.mockResolvedValue(RESPONSE);
  const { result } = setup();
  await act(() => result.current.chat.submit("  What is our NSE?  "));
  const msgs = result.current.conv.active.messages;
  expect(msgs.map((m) => m.kind)).toEqual(["user", "assistant"]);
  expect(new Set(msgs.map((m) => m.id)).size).toBe(2);
  expect(result.current.conv.active.title).toBe("What is our NSE?");
  expect(result.current.chat.busy).toBe(false);
});

test("Stop drops the pending placeholder and keeps the question", async () => {
  sendChatStream.mockRejectedValue(Object.assign(new Error("aborted"), { name: "AbortError" }));
  const { result } = setup();
  await act(() => result.current.chat.submit("hello"));
  expect(result.current.conv.active.messages.map((m) => m.kind)).toEqual(["user"]);
});

test("progress folds into the pending bubble without changing its id", async () => {
  let release: (r: ChatResponse) => void = () => {};
  sendChatStream.mockImplementation((_m, _h, _c, _a, onProgress) => {
    onProgress({ stage: "agent_started", agent: "limmon" });
    return new Promise((r) => { release = r; });
  });
  const { result } = setup();
  let done: Promise<void> = Promise.resolve();
  act(() => { done = result.current.chat.submit("limits?"); });
  const pending = result.current.conv.active.messages[1];
  expect(pending.kind === "pending" && pending.agents).toEqual({ limmon: "running" });
  const pendingId = pending.id;
  expect(typeof pendingId).toBe("string");
  await act(async () => { release(RESPONSE); await done; });
  expect(result.current.conv.active.messages[1].id).not.toBe(pendingId);
});
