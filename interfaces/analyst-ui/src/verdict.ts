import type { ChatResponse, EvaluationCheck, EvaluationStatus } from "./types";

/** One reason an answer is not fully grounded, and what the reader should do about it (P87). */
export interface GroundingConcern {
  cause: string;
  recheck: string;
}

/** The label the chip and the audit show, and every reason behind it — computed once, together. */
export interface GroundingReading {
  status: EvaluationStatus | null;
  concerns: GroundingConcern[];
}

/** Second-provider and error text is bounded before it is shown (UI requirement 4). */
function bounded(text: string | null | undefined, max: number): string {
  const t = (text ?? "").trim();
  return t.length > max ? `${t.slice(0, max)}…` : t;
}

/**
 * What to recheck when a named grounding check fails. The cause is the check's own code-computed
 * detail; this is fixed copy, keyed by check name, so the advice never comes from a model.
 */
const RECHECK_FOR_CHECK: Record<string, string> = {
  arguments_match_question:
    "Confirm the counterparties, dates and scenarios in the answer are the ones you asked about. If not, ask again with them spelled out.",
  calculations_completed:
    "Treat any ranking, total or change the answer states (a “largest rise”, an average, a difference) as unconfirmed, and ask again before relying on it.",
  failures_acknowledged:
    "A data lookup failed and the answer does not say so. Some figures from that system may be missing; ask again before relying on them.",
  claim_provenance:
    "Those statements carry no traceable source. Verify them in the source system before relying on them.",
  claims_trace_to_recorded_calls:
    "Those statements cite a tool with no record of running. Treat them as unconfirmed.",
  entity_resolved:
    "Confirm the answer is about the counterparty you meant. If not, name it more precisely.",
  tool_called:
    "No source system was queried, so treat any figure in this answer as unconfirmed.",
};
const DEFAULT_RECHECK = "Treat the affected part of the answer as unconfirmed.";

const AGENT_SHORTFALL: Record<string, string> = {
  FAILED: "did not return a result",
  PARTIAL: "returned only part of its data",
  REFUSED: "declined part of the question as outside its area",
};

function checkConcern(c: EvaluationCheck): GroundingConcern {
  const detail = bounded(c.detail, 240);
  return {
    cause:
      c.name === "arguments_match_question"
        ? `The independent checker thinks the lookups may not match your question: ${detail}`
        : detail,
    recheck: RECHECK_FOR_CHECK[c.name] ?? DEFAULT_RECHECK,
  };
}

/**
 * Answers evaluated before `calculations_completed` existed (P87) are kept in localStorage with
 * their old checks, and re-read on every reload. For those only, apply the same rule here: each
 * failed calculation needs its own later success from the same agent. Without this, a stored turn
 * whose ranking expressions failed and were never redone would now read "Grounding checked".
 */
function legacyCalculationConcern(response: ChatResponse): GroundingConcern | null {
  if (!response.evaluation || response.evaluation.checks.some((c) => c.name === "calculations_completed")) {
    return null;
  }
  const pending = new Map<string, number>();
  for (const c of response.tool_calls ?? []) {
    if (c.tool !== "calculate") continue;
    const n = pending.get(c.agent) ?? 0;
    pending.set(c.agent, c.ok ? Math.max(0, n - 1) : n + 1);
  }
  const unrecovered = [...pending.values()].reduce((a, b) => a + b, 0);
  if (unrecovered === 0) return null;
  return {
    cause: `${unrecovered} calculation(s) failed with no later successful calculation to replace them, so any ranking, total or change stated from that step was worked out by the model, not the calculator.`,
    recheck: RECHECK_FOR_CHECK.calculations_completed,
  };
}

/** Concerns from what the CODE computed for this turn — data quality, limitations, failures. */
function codeConcerns(response: ChatResponse): GroundingConcern[] {
  const out: GroundingConcern[] = [];
  if (response.error_state) {
    out.push({
      cause: `The turn ended with an error: ${bounded(response.error_state.message, 200)}`,
      recheck: "Ask the question again. Nothing in this turn should be relied on.",
    });
  }
  for (const l of response.limitations) {
    out.push({
      cause: `The answer states a limitation: ${bounded(l, 240)}`,
      recheck: "Treat that part of your question as unanswered, or ask about it on its own.",
    });
  }
  // A failed specialist normally leaves a limitation naming it; list it only when none does.
  for (const a of response.agents_consulted ?? []) {
    const shortfall = AGENT_SHORTFALL[a.status];
    if (shortfall && !response.limitations.some((l) => l.includes(a.agent))) {
      out.push({
        cause: `The ${a.agent} specialist ${shortfall}.`,
        recheck: "That part of your question is not covered here. Ask about it on its own.",
      });
    }
  }
  const calc = legacyCalculationConcern(response);
  if (calc) out.push(calc);
  if (response.data_quality === "STALE") {
    out.push({
      cause: "Some of the source data is marked stale.",
      recheck: `Check the as-of date${response.as_of_date ? ` (${response.as_of_date})` : ""} is recent enough for your purpose.`,
    });
  } else if (response.data_quality === "PARTIAL" && out.length === 0) {
    out.push({
      cause: "The source systems returned only part of the data.",
      recheck: "Treat the answer as incomplete, and ask about the missing part on its own.",
    });
  }
  return out;
}

/**
 * What the Provenance chip may claim, and why (P58, P46, P87).
 *
 * The evaluator is a second model's opinion; `data_quality`, `severity`, `limitations` and
 * `agents_consulted` are computed in code from real values. When they disagree, code wins on the
 * label — otherwise a turn where a specialist timed out could show "grounded" beside a LIMITED
 * badge. Every reason that lowers the label is returned with it, so the label is never shown
 * without its explanation, and a PARTIALLY_GROUNDED reading always carries at least one concern.
 *
 * Failed ledger rows no longer lower the label on their own (P87): a failed data lookup already
 * fails `failures_acknowledged` or leaves a limitation, and a failed calculation is judged by
 * `calculations_completed` — so the label and the checks below it use one rule, not two.
 *
 * This clamps the *display* only. The verdict on the response is left untouched.
 */
export function readGrounding(response: ChatResponse): GroundingReading {
  const verdict = response.evaluation;
  if (!verdict || verdict.status === "NOT_APPLICABLE") return { status: null, concerns: [] };

  const concerns = [
    ...codeConcerns(response),
    ...verdict.checks.filter((c) => !c.passed).map(checkConcern),
  ];
  if (verdict.status === "UNAVAILABLE" || verdict.status === "UNGROUNDED") {
    return { status: verdict.status, concerns };
  }
  if (verdict.status === "PARTIALLY_GROUNDED" && concerns.length === 0) {
    concerns.push({ cause: bounded(verdict.reason, 240), recheck: DEFAULT_RECHECK });
  }
  return { status: concerns.length > 0 ? "PARTIALLY_GROUNDED" : verdict.status, concerns };
}

export function displayedVerdict(response: ChatResponse): EvaluationStatus | null {
  return readGrounding(response).status;
}

/** Chip wording. Deliberately not "Verified": this is an advisory second opinion, not proof. */
export const VERDICT_CHIP_LABEL: Record<EvaluationStatus, string> = {
  GROUNDED: "Grounding checked",
  PARTIALLY_GROUNDED: "Partially grounded",
  UNGROUNDED: "Grounding unconfirmed",
  NOT_APPLICABLE: "",
  UNAVAILABLE: "Check unavailable",
};
