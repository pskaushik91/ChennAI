import type { ChatResponse, EvaluationStatus } from "./types";

/**
 * What the Provenance chip may claim, given what the CODE computed for this turn (P58, P46).
 *
 * The evaluator is a second model's opinion; `data_quality`, `severity`, `limitations` and
 * `agents_consulted` are computed in code from real values. When they disagree, code wins on the
 * badge — otherwise a turn where a specialist timed out could show "grounded" beside a LIMITED
 * badge and a limitation saying a domain is missing. That contradiction is the exact failure P46
 * records: a classification the code already made must be handed to whatever describes it.
 *
 * This clamps the *display* only. The verdict on the response is left untouched, and the modal
 * still shows the evaluator's own words and reasoning.
 */
export function displayedVerdict(response: ChatResponse): EvaluationStatus | null {
  const verdict = response.evaluation;
  if (!verdict || verdict.status === "NOT_APPLICABLE") return null;
  if (verdict.status === "UNAVAILABLE" || verdict.status === "UNGROUNDED") return verdict.status;

  const codeSaysIncomplete =
    response.data_quality === "PARTIAL" ||
    response.data_quality === "STALE" ||
    response.limitations.length > 0 ||
    !!response.error_state ||
    (response.agents_consulted ?? []).some(
      (a) => a.status === "FAILED" || a.status === "PARTIAL" || a.status === "REFUSED",
    ) ||
    (response.tool_calls ?? []).some((c) => !c.ok);

  if (codeSaysIncomplete) return "PARTIALLY_GROUNDED";
  return verdict.status;
}

/** Chip wording. Deliberately not "Verified": this is an advisory second opinion, not proof. */
export const VERDICT_CHIP_LABEL: Record<EvaluationStatus, string> = {
  GROUNDED: "Grounding checked",
  PARTIALLY_GROUNDED: "Partially grounded",
  UNGROUNDED: "Grounding unconfirmed",
  NOT_APPLICABLE: "",
  UNAVAILABLE: "Check unavailable",
};
