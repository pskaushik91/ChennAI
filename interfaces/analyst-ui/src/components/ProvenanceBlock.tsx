import { useRef, useState } from "react";
import { GroundingAudit } from "./GroundingAudit";
import { VERDICT_CHIP_LABEL, displayedVerdict } from "../verdict";
import type { ChatResponse } from "../types";

export function ProvenanceBlock({ response }: { response: ChatResponse }) {
  const [open, setOpen] = useState(true);
  // P58: the audit opens from its own button, not the header. The header is already the collapse
  // toggle, and overloading it would break both the collapse and its a11y contract.
  const [auditOpen, setAuditOpen] = useState(false);
  const auditBtnRef = useRef<HTMLButtonElement>(null);
  // Clamped to what the code-computed state supports — never a claim stronger than the badges.
  const verdict = displayedVerdict(response);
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

  return (
    <div className="provenance">
      <div className="provenance-head">
        <button
          className="provenance-toggle"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
        >
          <span className="provenance-title">Provenance</span>
          <span className="provenance-chevron">{open ? "▾" : "▸"}</span>
        </button>
        {verdict && (
          <span
            className={`provenance-verdict verdict-${verdict.toLowerCase()}`}
            title={response.evaluation?.reason}
          >
            {VERDICT_CHIP_LABEL[verdict]}
          </span>
        )}
        <button
          className="provenance-audit-btn"
          onClick={() => setAuditOpen(true)}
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
            auditBtnRef.current?.focus();
          }}
        />
      )}
    </div>
  );
}
