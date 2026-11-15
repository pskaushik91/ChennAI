// Tests for the fire-and-forget conversation purge (P49).
//
// Scoped to deleteConversation only. The chat calls are covered end-to-end by Playwright against
// the real API; what needs a unit test here is precisely the property that is invisible in a
// browser run when it holds and catastrophic when it breaks: this function must never throw or
// reject, because an unhandled rejection would log to the console and break the "zero console
// errors" assertion five specs enforce.
import { afterEach, describe, expect, test, vi } from "vitest";

import { CANVAS_UNREACHABLE, deleteConversation, fetchAgentCanvas } from "./api";

afterEach(() => {
  vi.restoreAllMocks();
});

test("issues a DELETE to the conversations endpoint", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200 });
  vi.stubGlobal("fetch", fetchMock);

  await deleteConversation("abc-123");

  expect(fetchMock).toHaveBeenCalledTimes(1);
  const [url, init] = fetchMock.mock.calls[0];
  expect(String(url)).toContain("/api/v1/conversations/abc-123");
  expect(init.method).toBe("DELETE");
});

test("percent-encodes the id so an odd conversation id cannot break the path", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200 });
  vi.stubGlobal("fetch", fetchMock);

  await deleteConversation("a/b?c=1 d");

  expect(String(fetchMock.mock.calls[0][0])).toContain("a%2Fb%3Fc%3D1%20d");
});

test("a network failure is swallowed, not thrown", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Failed to fetch")));
  await expect(deleteConversation("abc-123")).resolves.toBeUndefined();
});

test("a non-OK response is swallowed too (the conversation is already gone locally)", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 500 }));
  await expect(deleteConversation("abc-123")).resolves.toBeUndefined();
});

describe("fetchAgentCanvas", () => {
  test("resolves with the canvas on 200", async () => {
    const body = { revision: 0, nodes: [] };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => body }));
    await expect(fetchAgentCanvas()).resolves.toEqual(body);
    expect(String((fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0][0])).toContain(
      "/api/v1/agents",
    );
  });

  test("a 503 throws the envelope's message, not the payload", async () => {
    const envelope = { error: { code: "UPSTREAM_UNAVAILABLE", message: "Unavailable here." } };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 503, json: async () => envelope }));
    await expect(fetchAgentCanvas()).rejects.toThrow("Unavailable here.");
  });

  test("a network failure throws a fixed message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(fetchAgentCanvas()).rejects.toThrow(CANVAS_UNREACHABLE);
  });
});
