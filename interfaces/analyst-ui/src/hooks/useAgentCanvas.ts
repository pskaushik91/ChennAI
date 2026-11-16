// The Agent Canvas's data (T1.5) and, since P81, its in-memory edit drafts. Drafts live only in
// this hook — never in browser storage — and survive switching between agents and a 409 reload.
import { useCallback, useEffect, useState } from "react";

import {
  AgentConfigWriteError,
  CANVAS_UNREACHABLE,
  fetchAgentCanvas,
  resetAgent,
  resetAllAgents,
  revertAgentConfig,
  saveAgentOverride,
} from "../api";
import { type Draft, isDirty, sparseOverride } from "../components/canvas/draft";
import type { AgentCanvasResponse } from "../types";

export type CanvasStatus = "loading" | "ready" | "error";

export const CONFLICT_NOTICE = "Someone else saved first. Review and save again.";
export const READ_ONLY_NOTICE = "Editing is switched off for this deployment.";
export const ADJUSTED_NOTICE = "Reverted. Edits that no longer fit today's agents were left out for:";

export interface AgentCanvasState {
  canvas: AgentCanvasResponse | null;
  status: CanvasStatus;
  error: string | null;
  reload: () => void;
  drafts: Record<string, Draft>;
  setDraft: (agent: string, draft: Draft) => void;
  discard: (agent: string) => void;
  dirtyAgents: string[];
  save: (agent: string) => Promise<boolean>;
  reset: (agent: string) => Promise<boolean>;
  resetAll: () => Promise<boolean>;
  revert: (revision: number) => Promise<boolean>;
  busy: boolean;
  notice: string | null;
}

export function useAgentCanvas(): AgentCanvasState {
  const [canvas, setCanvas] = useState<AgentCanvasResponse | null>(null);
  const [status, setStatus] = useState<CanvasStatus>("loading");
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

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

  // A quiet refresh after a refused write: the tree stays on screen and the drafts are kept.
  const refresh = useCallback(async () => {
    try {
      setCanvas(await fetchAgentCanvas());
    } catch {
      /* the notice already says what went wrong; the stale canvas stays visible */
    }
  }, []);

  const setDraft = useCallback((agent: string, draft: Draft) => {
    setDrafts((d) => ({ ...d, [agent]: draft }));
  }, []);
  const discard = useCallback((agent: string) => {
    setDrafts((d) => {
      const { [agent]: _dropped, ...rest } = d;
      return rest;
    });
  }, []);

  async function write(run: (revision: number) => Promise<AgentCanvasResponse>,
                       done: (body: AgentCanvasResponse) => void): Promise<boolean> {
    if (!canvas) return false;
    setBusy(true);
    try {
      const body = await run(canvas.revision);
      setCanvas(body);
      setNotice(null);
      done(body);
      return true;
    } catch (e) {
      const status = e instanceof AgentConfigWriteError ? e.status : 0;
      setNotice(status === 409 ? CONFLICT_NOTICE : status === 403 ? READ_ONLY_NOTICE
                : e instanceof Error ? e.message : CANVAS_UNREACHABLE);
      if (status === 409 || status === 403) await refresh();
      return false;
    } finally {
      setBusy(false);
    }
  }

  const nodeOf = (agent: string) => canvas?.nodes.find((n) => n.name === agent);

  const save = (agent: string) => {
    const node = nodeOf(agent);
    const draft = drafts[agent];
    if (!node || !draft) return Promise.resolve(false);
    return write((rev) => saveAgentOverride(agent, sparseOverride(node, draft), rev),
                 () => discard(agent));
  };
  const reset = (agent: string) => write((rev) => resetAgent(agent, rev), () => discard(agent));
  const resetAll = () => write((rev) => resetAllAgents(rev), () => setDrafts({}));
  // A revert replaces every agent's edits, so every draft goes; edits the old revision held that
  // today's agents no longer accept were dropped by the server, and the notice names whose.
  const revert = (revision: number) => write((rev) => revertAgentConfig(revision, rev), (body) => {
    setDrafts({});
    const labels = body.adjusted_agents.map((a) => body.nodes.find((n) => n.name === a)?.label ?? a);
    if (labels.length) setNotice(`${ADJUSTED_NOTICE} ${labels.join(", ")}.`);
  });

  const dirtyAgents = (canvas?.nodes ?? [])
    .filter((n) => isDirty(n, drafts[n.name]))
    .map((n) => n.name);

  return { canvas, status, error, reload, drafts, setDraft, discard, dirtyAgents, save, reset,
           resetAll, revert, busy, notice };
}
