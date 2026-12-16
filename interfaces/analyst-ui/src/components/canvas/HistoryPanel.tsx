import { useEffect, useState } from "react";

import { CANVAS_UNREACHABLE, fetchAgentHistory, fetchAgentRevision } from "../../api";
import type { AgentCanvasResponse, AgentConfigDocument, RevisionInfo } from "../../types";
import { type AgentChange, actionLabel, changesSince, formatWhen } from "./history";

/** "Rev 7 · 15 Nov 2026 14:02 UTC · Saved · LimMon Limits" — agents by their canvas label. */
function summary(info: RevisionInfo, canvas: AgentCanvasResponse): string {
  const labels = info.agents_changed.map((a) => canvas.nodes.find((n) => n.name === a)?.label ?? a);
  return [`Rev ${info.revision}`, formatWhen(info.created_at), actionLabel(info.action),
          labels.length ? labels.join(", ") : "No agents changed"].join(" · ");
}

function errorText(e: unknown): string {
  return e instanceof Error ? e.message : CANVAS_UNREACHABLE;
}

function Changes({ revision, changes }: { revision: number; changes: AgentChange[] }) {
  return (
    <div className="history-changes">
      {changes.map((c) => (
        <section key={c.agent} className="canvas-section" aria-label={`${c.label} changes`}>
          <h4 className="history-agent">{c.label}</h4>
          {c.fields.map((f) => (
            <div key={f.field} className="history-field">
              <p className="canvas-section-label">{f.field}</p>
              <p className="history-block-label">At revision {revision}</p>
              <p className="canvas-section-text">{f.then}</p>
              <p className="history-block-label">Now</p>
              <p className="canvas-section-text">{f.now}</p>
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}

function Detail({ info, canvas, editable, onRevert }: {
  info: RevisionInfo;
  canvas: AgentCanvasResponse;
  editable: boolean;
  onRevert: (info: RevisionInfo, changes: AgentChange[]) => void;
}) {
  const [document, setDocument] = useState<AgentConfigDocument | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    setDocument(null);
    setError(null);
    fetchAgentRevision(info.revision, controller.signal)
      .then((body) => { if (!controller.signal.aborted) setDocument(body.document); })
      .catch((e: unknown) => { if (!controller.signal.aborted) setError(errorText(e)); });
    return () => controller.abort();
  }, [info.revision]);

  if (error) return <p className="canvas-note" role="alert">{error}</p>;
  if (!document) return <p className="canvas-note" role="status">Loading revision {info.revision}…</p>;
  const changes = changesSince(canvas.nodes, document);
  return (
    <div className="history-detail">
      {changes.length === 0 ? (
        <p className="canvas-note">Revision {info.revision} matches the current configuration.</p>
      ) : (
        <Changes revision={info.revision} changes={changes} />
      )}
      <button type="button" className="canvas-primary history-revert"
              disabled={!editable || changes.length === 0} onClick={() => onRevert(info, changes)}>
        Revert to this revision
      </button>
    </div>
  );
}

/**
 * The Agent Canvas's revision history (P82), shown in place of the inspector: every saved,
 * reset and reverted revision, newest first, the current one marked. Selecting one shows what
 * reverting to it would change, per agent; the revert itself goes through the canvas's confirm.
 * There is no author column: the platform has no authentication.
 */
export function HistoryPanel({ canvas, editable, onRevert }: {
  canvas: AgentCanvasResponse;
  editable: boolean;
  onRevert: (info: RevisionInfo, changes: AgentChange[]) => void;
}) {
  const [revisions, setRevisions] = useState<RevisionInfo[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    fetchAgentHistory(controller.signal)
      .then((body) => { if (!controller.signal.aborted) setRevisions(body.revisions); })
      .catch((e: unknown) => { if (!controller.signal.aborted) setError(errorText(e)); });
    return () => controller.abort();
  }, [canvas.revision]);

  const info = revisions?.find((r) => r.revision === selected) ?? null;
  return (
    <aside className="canvas-inspector history-panel" aria-label="Revision history">
      <header className="canvas-inspector-head">
        <h3 className="canvas-inspector-title">History</h3>
        <p className="canvas-inspector-purpose">
          Every saved change, newest first. Select one to see what reverting to it would change.
        </p>
      </header>
      <div className="canvas-panel">
        {error && <p className="canvas-note" role="alert">{error}</p>}
        {!error && revisions === null && <p className="canvas-note" role="status">Loading history…</p>}
        {revisions?.length === 0 && <p className="canvas-note">No saved changes yet.</p>}
        {revisions && revisions.length > 0 && (
          <ul className="history-list" aria-label="Revisions">
            {revisions.map((r) => (
              <li key={r.revision}>
                <button type="button" aria-pressed={r.revision === selected}
                        className={`history-item${r.revision === selected ? " selected" : ""}`}
                        onClick={() => setSelected(r.revision)}>
                  <span>{summary(r, canvas)}</span>
                  {r.revision === canvas.revision && <span className="canvas-tag">Current</span>}
                </button>
              </li>
            ))}
          </ul>
        )}
        {info && <Detail key={info.revision} info={info} canvas={canvas} editable={editable} onRevert={onRevert} />}
      </div>
    </aside>
  );
}
