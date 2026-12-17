import { useRef, useState } from "react";
import { GroundingAudit } from "./GroundingAudit";
import { VERDICT_CHIP_LABEL, readGrounding } from "../verdict";
import type { ChatResponse } from "../types";

export function ProvenanceBlock({ response }: { response: ChatResponse }) {
  // Collapsed by default: across a few turns the expanded grid plus one card per claim made the
  // provenance taller than the answer it grounds. UI requirement 4 still binds — collapsible is
  // fine, fully hidden is not — so the collapsed header carries a grounding digest rather than
  // just a title, and the verdict chip and audit button stay visible in both states.
  const [open, setOpen] = useState(false);
  // P58: the audit opens from its own button, not the header. The header is already the collapse
  // toggle, and overloading it would break both the collapse and its a11y contract.
  const [auditOpen, setAuditOpen] = useState(false);
  const auditBtnRef = useRef<HTMLButtonElement>(null);
  // Either the chip or the audit button opens the audit; focus returns to whichever did.
  const openerRef = useRef<HTMLButtonElement | null>(null);
  const openAudit = (opener: HTMLButtonElement) => {
    openerRef.current = opener;
    setAuditOpen(true);
  };
  // Clamped to what the code-computed state supports — never a claim stronger than the badges.
  const { status: verdict, concerns } = readGrounding(response);
  // The chip says why on hover, and opens the audit's full explanation on click (P87) — it used
  // to show the evaluator's own reason, which never explained a label the code had lowered.
  const chipWhy =
    concerns.length > 0
      ? `${concerns[0].cause}${concerns.length > 1 ? ` (+${concerns.length - 1} more)` : ""}`
      : (response.evaluation?.reason ?? "");
  // A FAILED data turn has no claims, no source systems and no as-of date — but it DID call
  // tools, and showing that the system tried and the tool failed is the whole point of the audit.
  // Without `tool_calls` here the block never rendered on exactly the turn the evaluator exists
  // to check. A conversational turn has an empty ledger, so it still renders nothing (rule 9).
  const hasProvenance =
    response.provenance.length > 0 ||
    response.source_systems.length > 0 ||
    !!response.as_of_date ||
    (response.tool_calls?.length ?? 0) > 0 ||
    // A specialist that timed out made no tool call but IS a recorded consultation. Without this
    // the audit stayed hidden on a turn whose whole story is "we asked, and it failed".
    (response.agents_consulted?.length ?? 0) > 0;

  if (!hasProvenance) return null;

  // The three facts a reader needs to trust a figure at a glance — the same values the grid
  // repeats when open, so the digest is shown only while collapsed. The fallback keeps a FAILED
  // turn honest: it says there was no source data rather than showing an empty line.
  const digest =
    [response.source_systems.join(", "), response.as_of_date, response.data_quality]
      .filter(Boolean)
      .join(" · ") || "No source data";

  return (
    <div className="provenance">
      <div className="provenance-head">
        <button
          className="provenance-toggle"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
        >
          <span className="provenance-title">Provenance</span>
          {!open && <span className="provenance-digest">{digest}</span>}
          <span className="provenance-expand">{open ? "Hide details ▾" : "Show details ▸"}</span>
        </button>
        {verdict && (
          <button
            type="button"
            className={`provenance-verdict verdict-${verdict.toLowerCase()}`}
            title={chipWhy.length > 300 ? `${chipWhy.slice(0, 300)}…` : chipWhy}
            aria-label={`${VERDICT_CHIP_LABEL[verdict]}${
              concerns.length > 0 ? `, ${concerns.length} reason${concerns.length === 1 ? "" : "s"}` : ""
            }. Open the grounding audit for why.`}
            aria-haspopup="dialog"
            onClick={(e) => openAudit(e.currentTarget)}
          >
            {VERDICT_CHIP_LABEL[verdict]}
          </button>
        )}
        <button
          className="provenance-audit-btn"
          onClick={(e) => openAudit(e.currentTarget)}
          aria-haspopup="dialog"
          ref={auditBtnRef}
        >
          View grounding audit
        </button>
      </div>
      {open && (
        <div className="provenance-body">
          <dl className="provenance-grid">
            <dt>Source systems</dt>
            <dd>{response.source_systems.join(", ") || "—"}</dd>
            <dt>Tools used</dt>
            <dd>{response.tools_used.join(", ") || "—"}</dd>
            <dt>As of</dt>
            <dd>{response.as_of_date ?? "—"}</dd>
            <dt>Data quality</dt>
            <dd>{response.data_quality ?? "—"}</dd>
            <dt>Correlation ID</dt>
            <dd className="mono">{response.correlation_id}</dd>
          </dl>
          {response.provenance.length > 0 && (
            <ul className="provenance-claims">
              {response.provenance.map((p, i) => (
                <li key={i}>
                  <span className="claim-text">{p.text}</span>
                  <span className="claim-src">
                    {p.source_system} · {p.tool} · as of {p.as_of_date} · {p.data_quality}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {auditOpen && (
        <GroundingAudit
          response={response}
          onClose={() => {
            setAuditOpen(false);
            // Closing unmounts the focused close button; without this focus falls to <body>
            // and a keyboard user loses their place (rule 9, and the hook's own contract).
            (openerRef.current ?? auditBtnRef.current)?.focus();
          }}
        />
      )}
    </div>
  );
}
