// The Agent Canvas's data (Agent Canvas T1.5): one GET /api/v1/agents, reloadable on demand.
// Read-only in Phase 1; nothing here is persisted in the browser.
import { useCallback, useEffect, useState } from "react";

import { CANVAS_UNREACHABLE, fetchAgentCanvas } from "../api";
import type { AgentCanvasResponse } from "../types";

export type CanvasStatus = "loading" | "ready" | "error";

export interface AgentCanvasState {
  canvas: AgentCanvasResponse | null;
  status: CanvasStatus;
  error: string | null;
  reload: () => void;
}

export function useAgentCanvas(): AgentCanvasState {
  const [canvas, setCanvas] = useState<AgentCanvasResponse | null>(null);
  const [status, setStatus] = useState<CanvasStatus>("loading");
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setStatus("loading");
    setError(null);
    fetchAgentCanvas(controller.signal)
      .then((body) => {
        if (controller.signal.aborted) return;
        setCanvas(body);
        setStatus("ready");
      })
      .catch((e: unknown) => {
        if (controller.signal.aborted) return;
        setError(e instanceof Error ? e.message : CANVAS_UNREACHABLE);
        setStatus("error");
      });
    return () => controller.abort();
  }, [attempt]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);
  return { canvas, status, error, reload };
}
