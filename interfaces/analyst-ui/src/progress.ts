// Progress-label rendering for an in-flight turn (P45).
//
// Extracted from App.tsx so it is unit-testable: specialists now run in PARALLEL, so the label
// has to describe a set of specialists in flight rather than a single "current" one.

import type { AgentProgressState, PendingMessage, ProgressEventData } from "./types";

export const PROGRESS_LABELS: Record<string, string> = {
  classifying: "Classifying the question…",
  resolving_entities: "Resolving entities…",
  agent_started: "Consulting specialists",
  agent_finished: "Consulting specialists",
  agent_running: "Consulting specialist", // legacy alias; kept so a stale bundle degrades gracefully
  synthesizing: "Synthesizing grounded answer…",
  evaluating: "Checking the answer is grounded…", // P58
};

/** Fold one progress event into the pending message's state. */
export function applyProgress(prev: PendingMessage, ev: ProgressEventData): PendingMessage {
  const agents: Record<string, AgentProgressState> = { ...(prev.agents ?? {}) };
  if (ev.agent && ev.stage === "agent_started") {
    agents[ev.agent] = "running";
  } else if (ev.agent && ev.stage === "agent_finished") {
    agents[ev.agent] = (ev.status as AgentProgressState) ?? "OK";
  }
  return { kind: "pending", stage: ev.stage, agent: ev.agent ?? null, agents };
}

/** Human-readable status line for the pending bubble. */
export function progressLabel(m: Pick<PendingMessage, "stage" | "agent" | "agents">): string {
  if (!m.stage) return "Consulting source systems…";

  const entries = Object.entries(m.agents ?? {});
  if (entries.length > 0 && (m.stage === "agent_started" || m.stage === "agent_finished")) {
    // Running first, then completed — so the eye lands on what is still outstanding.
    const running = entries.filter(([, s]) => s === "running").map(([n]) => `${n}…`);
    const done = entries
      .filter(([, s]) => s !== "running")
      .map(([n, s]) => `${n} ${s === "OK" ? "✓" : "⚠"}`);
    return `${PROGRESS_LABELS.agent_started}: ${[...running, ...done].join(", ")}`;
  }

  // Legacy single-agent event shape.
  if (m.stage === "agent_running") {
    return `${PROGRESS_LABELS.agent_running}: ${m.agent ?? "…"}…`;
  }
  return PROGRESS_LABELS[m.stage] ?? "Working…";
}
