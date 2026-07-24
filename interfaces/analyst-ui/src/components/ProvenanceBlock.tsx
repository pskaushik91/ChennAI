import { useState } from "react";
import type { ChatResponse } from "../types";

export function ProvenanceBlock({ response }: { response: ChatResponse }) {
  const [open, setOpen] = useState(true);
  const hasProvenance =
    response.provenance.length > 0 ||
    response.source_systems.length > 0 ||
    !!response.as_of_date;

  if (!hasProvenance) return null;

  return (
    <div className="provenance">
      <button className="provenance-toggle" onClick={() => setOpen((v) => !v)}>
        <span className="provenance-title">Provenance</span>
        <span className="provenance-chevron">{open ? "▾" : "▸"}</span>
      </button>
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
    </div>
  );
}
