import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { CANVAS_UNREACHABLE } from "../api";
import { useAgentCanvas } from "./useAgentCanvas";

afterEach(() => vi.restoreAllMocks());

const CANVAS = { revision: 0, writable: false, store_available: true, selectable_models: [],
                 nodes: [], correlation_id: "c" };

test("loads the canvas", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => CANVAS }));
  const { result } = renderHook(() => useAgentCanvas());
  expect(result.current.status).toBe("loading");
  await waitFor(() => expect(result.current.status).toBe("ready"));
  expect(result.current.canvas).toEqual(CANVAS);
});

test("a 503 is an error state with the envelope's message", async () => {
  const envelope = { error: { code: "UPSTREAM_UNAVAILABLE", message: "Unavailable here." } };
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 503, json: async () => envelope }));
  const { result } = renderHook(() => useAgentCanvas());
  await waitFor(() => expect(result.current.status).toBe("error"));
  expect(result.current.error).toBe("Unavailable here.");
  expect(result.current.canvas).toBeNull();
});

test("a network failure is an error state, and reload retries", async () => {
  const fetchMock = vi.fn()
    .mockRejectedValueOnce(new TypeError("Failed to fetch"))
    .mockResolvedValue({ ok: true, status: 200, json: async () => CANVAS });
  vi.stubGlobal("fetch", fetchMock);
  const { result } = renderHook(() => useAgentCanvas());
  await waitFor(() => expect(result.current.status).toBe("error"));
  expect(result.current.error).toBe(CANVAS_UNREACHABLE);
  act(() => result.current.reload());
  await waitFor(() => expect(result.current.status).toBe("ready"));
  expect(fetchMock).toHaveBeenCalledTimes(2);
});
