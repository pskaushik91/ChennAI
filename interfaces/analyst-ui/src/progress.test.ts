import { describe, expect, it } from "vitest";
import { applyProgress, progressLabel } from "./progress";
import type { PendingMessage, Stage } from "./types";

const empty: PendingMessage = { kind: "pending" };

describe("applyProgress", () => {
  it("marks a specialist running on agent_started", () => {
    const out = applyProgress(empty, { stage: "agent_started", agent: "nse-stress" });
    expect(out.agents).toEqual({ "nse-stress": "running" });
  });

  it("keeps earlier specialists visible when another starts (parallel fan-out)", () => {
    let m = applyProgress(empty, { stage: "agent_started", agent: "nse-stress" });
    m = applyProgress(m, { stage: "agent_started", agent: "limmon" });
    expect(m.agents).toEqual({ "nse-stress": "running", limmon: "running" });
  });

  it("records the outcome on agent_finished", () => {
    let m = applyProgress(empty, { stage: "agent_started", agent: "limmon" });
    m = applyProgress(m, { stage: "agent_finished", agent: "limmon", status: "FAILED" });
    expect(m.agents).toEqual({ limmon: "FAILED" });
  });

  it("defaults a finish with no status to OK", () => {
    const m = applyProgress(empty, { stage: "agent_finished", agent: "jira" });
    expect(m.agents).toEqual({ jira: "OK" });
  });

  it("leaves the agent map untouched for non-agent stages", () => {
    let m = applyProgress(empty, { stage: "agent_started", agent: "nse-stress" });
    m = applyProgress(m, { stage: "synthesizing" });
    expect(m.agents).toEqual({ "nse-stress": "running" });
    expect(m.stage).toBe("synthesizing");
  });
});

describe("progressLabel", () => {
  it("falls back before any event arrives", () => {
    expect(progressLabel({})).toBe("Consulting source systems…");
  });

  it("names a single running specialist", () => {
    const m = applyProgress(empty, { stage: "agent_started", agent: "nse-stress" });
    expect(progressLabel(m)).toBe("Consulting specialists: nse-stress…");
  });

  it("names several specialists in flight at once", () => {
    let m = applyProgress(empty, { stage: "agent_started", agent: "nse-stress" });
    m = applyProgress(m, { stage: "agent_started", agent: "limmon" });
    expect(progressLabel(m)).toBe("Consulting specialists: nse-stress…, limmon…");
  });

  it("shows running specialists before completed ones", () => {
    let m = applyProgress(empty, { stage: "agent_started", agent: "nse-stress" });
    m = applyProgress(m, { stage: "agent_started", agent: "limmon" });
    m = applyProgress(m, { stage: "agent_finished", agent: "nse-stress", status: "OK" });
    expect(progressLabel(m)).toBe("Consulting specialists: limmon…, nse-stress ✓");
  });

  it("flags a failed specialist", () => {
    let m = applyProgress(empty, { stage: "agent_started", agent: "limmon" });
    m = applyProgress(m, { stage: "agent_finished", agent: "limmon", status: "FAILED" });
    expect(progressLabel(m)).toBe("Consulting specialists: limmon ⚠");
  });

  it("renders the fixed stages", () => {
    expect(progressLabel({ stage: "classifying" })).toBe("Classifying the question…");
    expect(progressLabel({ stage: "synthesizing" })).toBe("Synthesizing grounded answer…");
  });

  it("treats the retired agent_running alias as an unknown stage (T7.4)", () => {
    expect(progressLabel({ stage: "agent_running" as Stage, agent: "jira" })).toBe("Working…");
  });

  it("degrades gracefully on an unknown stage", () => {
    expect(progressLabel({ stage: "something-new" as Stage })).toBe("Working…");
  });
});

describe("evaluating stage (P58)", () => {
  it("has its own label rather than the generic fallback", () => {
    expect(progressLabel({ stage: "evaluating", agent: null, agents: {} })).toBe(
      "Checking the answer is grounded…",
    );
  });

  it("an unknown stage still degrades gracefully", () => {
    expect(progressLabel({ stage: "who_knows" as Stage, agent: null, agents: {} })).toBe("Working…");
  });
});
