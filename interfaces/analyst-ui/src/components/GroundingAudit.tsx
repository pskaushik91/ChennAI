import { useRef } from "react";
import { createPortal } from "react-dom";
import { useFocusTrap } from "../hooks/useFocusTrap";
import type { ChatResponse, EvaluationStatus, ToolCallRecord } from "../types";
import { readGrounding } from "../verdict";

/**
 * The evaluator's prose is the only text in the product written by a second, deliberately
 * unconstrained provider. Bound it before it reaches the DOM: a runaway or hostile completion
 * cannot flood the dialog, and the reader can see it was cut.
 */
function bounded(text: string | null | undefined, max: number): string {
  const t = (text ?? "").trim();
  return t.length > max ? `${t.slice(0, max)}…` : t;
}

const VERDICT_LABEL: Record<EvaluationStatus, string> = {
  GROUNDED: "Grounded in system data",
  PARTIALLY_GROUNDED: "Partially grounded",
  UNGROUNDED: "Grounding not confirmed",
  NOT_APPLICABLE: "No data claims to check",
  UNAVAILABLE: "Independent check unavailable",
};

const KIND_LABEL: Record<ToolCallRecord["kind"], string> = {
  gateway: "source system",
  runtime: "runtime",
  knowledge: "knowledge graph",
};

/** Arguments are IDs, dates and names — safe to show. Tool RESULTS never appear here (UI rule 7). */
function formatArgs(args: Record<string, unknown>): string {
  const entries = Object.entries(args ?? {});
  if (entries.length === 0) return "no arguments";
  return entries
    .map(([k, v]) => {
      const raw = typeof v === "string" ? v : JSON.stringify(v);
      const value = raw && raw.length > 60 ? `${raw.slice(0, 60)}…` : raw;
      return `${k}=${value}`;
    })
    .join("  ");
}

/**
 * The audit behind the Provenance section (P58) — what the system actually did to answer.
 *
 * Everything here is a record of real execution: the specialists that ran, every tool call in
 * order with the arguments it was given, and which of them failed. The verdict at the top is an
 * independent model's read of that record; it is advisory, and the answer stands on the runtime's
 * own tool-first enforcement either way.
 */
export function GroundingAudit({
  response,
  onClose,
}: {
  response: ChatResponse;
  onClose: () => void;
}) {
  const modalRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  useFocusTrap(modalRef, onClose, closeRef);

  const verdict = response.evaluation;
  // Clamped the same way as the chip, so the modal and the badge cannot disagree.
  const { status: shown, concerns } = readGrounding(response);
  const calls = response.tool_calls ?? [];
  const consulted = response.agents_consulted ?? [];
  const failed = calls.filter((c) => !c.ok).length;

  // Rendered into document.body rather than in place. `ProvenanceBlock` sits inside a `.bubble`,
  // and `.bubble`'s entrance animation leaves a resolved identity transform behind, which makes
  // every message its own stacking context — so an in-place overlay's z-index only ever competed
  // WITHIN one bubble and was painted under the topbar, the composer and every later message.
  return createPortal(
    <div
      className="arch-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Grounding audit"
      onClick={onClose}
    >
      <div className="arch-modal audit-modal" ref={modalRef} onClick={(e) => e.stopPropagation()}>
        <header className="arch-head">
          <div>
            <h2 className="arch-title">Grounding audit</h2>
            <p className="arch-sub">
              Exactly what ChennAI called to answer this question, recorded as it ran.
            </p>
          </div>
          <button className="arch-close" onClick={onClose} aria-label="Close grounding audit" ref={closeRef}>
            ×
          </button>
        </header>

        {/* tabIndex makes the scrollable panel keyboard-reachable; the label tells a screen
            reader what it is scrolling. Both are required by axe for a scrollable region. */}
        <div className="audit-body" tabIndex={0} role="region" aria-label="Grounding audit detail">
          {verdict && (
            <section className="audit-section">
              <h3 className="audit-h">Independent check</h3>
              <p className={`audit-verdict audit-verdict-${(shown ?? verdict.status).toLowerCase()}`}>
                {VERDICT_LABEL[shown ?? verdict.status]}
              </p>
              {concerns.length > 0 ? (
                <div className="audit-why">
                  <h4 className="audit-why-h">
                    {shown === "PARTIALLY_GROUNDED"
                      ? `Why it is not fully grounded (${concerns.length} reason${concerns.length === 1 ? "" : "s"})`
                      : "What to be aware of"}
                  </h4>
                  <ol className="audit-concerns">
                    {concerns.map((c, i) => (
                      <li key={i}>
                        <p className="audit-concern-cause">{c.cause}</p>
                        <p className="audit-concern-recheck">
                          <strong>What to recheck:</strong> {c.recheck}
                        </p>
                      </li>
                    ))}
                  </ol>
                </div>
              ) : (
                shown === "GROUNDED" && (
                  <p className="audit-why-ok">
                    Every check below passed. Every failed calculation, if any, was followed by its own successful one.
                  </p>
                )
              )}
              <p className="audit-reason">
                <span className="audit-reason-label">Independent model&rsquo;s view:</span>{" "}
                {bounded(verdict.reason, 600)}
              </p>
              {verdict.checks.length > 0 && (
                <ul className="audit-checks">
                  {verdict.checks.map((c, i) => {
                    // Everything except the argument judgement is computed in code from the
                    // recorded turn, so it is a fact rather than an opinion. Labelling which is
                    // which is the honest thing to show — and the reason the audit still stands
                    // when the independent model cannot be reached.
                    const fromModel = c.name === "arguments_match_question";
                    return (
                      <li key={i}>
                        <span className="audit-check-mark" aria-hidden="true">
                          {c.passed ? "✓" : "!"}
                        </span>
                        <span className="audit-check-name">
                          {bounded(c.name.replace(/_/g, " "), 60)}
                          <span className="audit-check-origin">
                            {fromModel ? "independent model" : "verified in code"}
                          </span>
                        </span>
                        <span className="audit-check-detail">{bounded(c.detail, 240)}</span>
                      </li>
                    );
                  })}
                </ul>
              )}
              {verdict.clarification_suggested && (
                <p className="audit-clarify">
                  <strong>Worth asking:</strong> {bounded(verdict.clarification_suggested, 300)}
                </p>
              )}
              <p className="audit-note">
                Checks marked <em>verified in code</em> are computed from the recorded run and
                cannot be mistaken. The argument judgement was reviewed by{" "}
                {verdict.model ? (
                  <strong className="audit-model">{verdict.model}</strong>
                ) : (
                  "a separate model"
                )}
                , running on a different provider from the models that produced this answer — so no
                model checked its own work. Advisory only: it does not change the response, its
                data-quality state, or its badges.
              </p>
            </section>
          )}

          <section className="audit-section">
            <h3 className="audit-h">Agents consulted</h3>
            {consulted.length === 0 ? (
              <p className="audit-empty">Answered by the orchestrator directly — no specialist ran.</p>
            ) : (
              <ul className="audit-agents">
                {consulted.map((a) => (
                  <li key={a.agent}>
                    <span className="audit-agent-name">{a.agent}</span>
                    <span className={`audit-agent-status status-${a.status.toLowerCase()}`}>
                      {a.status}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="audit-section">
            <h3 className="audit-h">
              Tool calls{" "}
              <span className="audit-count">
                {calls.length} call{calls.length === 1 ? "" : "s"}
                {failed > 0 ? `, ${failed} failed` : ""}
              </span>
            </h3>
            {calls.length === 0 ? (
              <p className="audit-empty">
                No tools were called for this turn, so it states no figures from the source systems.
              </p>
            ) : (
              <ol className="audit-calls">
                {calls.map((c, i) => (
                  <li key={i} className={c.ok ? "" : "audit-call-failed"}>
                    <div className="audit-call-head">
                      <span className="audit-call-agent">{c.agent}</span>
                      <span className="audit-call-tool mono">{c.tool}</span>
                      <span className="audit-call-kind">{KIND_LABEL[c.kind]}</span>
                      <span className={`audit-call-outcome ${c.ok ? "ok" : "bad"}`}>
                        {c.ok ? "ok" : (c.error_code ?? "failed")}
                      </span>
                    </div>
                    <div className="audit-call-args mono">{formatArgs(c.arguments)}</div>
                  </li>
                ))}
              </ol>
            )}
          </section>

          {response.provenance.length > 0 && (
            <section className="audit-section">
              <h3 className="audit-h">Claims and their sources</h3>
              <ul className="audit-claims">
                {response.provenance.map((p, i) => (
                  <li key={i}>
                    <span className="claim-text">{p.text}</span>
                    <span className="claim-src">
                      {p.source_system} · {p.tool} · as of {p.as_of_date} · {p.data_quality}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <p className="audit-cid">
            Correlation ID <span className="mono">{response.correlation_id}</span>
          </p>
        </div>
      </div>
    </div>,
    document.body,
  );
}
