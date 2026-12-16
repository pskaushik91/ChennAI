import type { ReactNode } from "react";

import type { AgentNode } from "../../types";
import type { Draft } from "./draft";

const OFF_CONSEQUENCE: Record<AgentNode["kind"], string> = {
  orchestrator: "",
  specialist: "Questions that need this specialist will report it as unavailable.",
  evaluator: "Answers will carry no independent grounding check.",
};

function ReadOnlyRows({ node, editableIters }: { node: AgentNode; editableIters: boolean }) {
  const rows: [string, ReactNode][] = [
    ["Routing keywords", node.keywords.length ? node.keywords.join(", ") : "None — not routed by keyword"],
    ...(editableIters ? [] : [["Max tool iterations", node.max_iters ?? "Not applicable"] as [string, ReactNode]]),
    ["Timeout", node.timeout_seconds != null ? `${node.timeout_seconds} s` : "Not applicable"],
  ];
  return (
    <dl className="canvas-settings">
      {rows.map(([term, value]) => (
        <div key={term}>
          <dt>{term}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function EnabledSwitch({ node, draft, disabled, onChange }: {
  node: AgentNode; draft: Draft; disabled: boolean; onChange: (d: Draft) => void;
}) {
  const id = `canvas-enabled-${node.name}`;
  return (
    <div className="canvas-setting">
      <div className="canvas-switch-row">
        <span id={id} className="canvas-setting-label">Enabled</span>
        <button type="button" role="switch" aria-checked={draft.enabled} aria-labelledby={id}
                aria-describedby={`${id}-hint`} disabled={disabled}
                className={`canvas-switch${draft.enabled ? " on" : ""}`}
                onClick={() => onChange({ ...draft, enabled: !draft.enabled })}>
          <span className="canvas-switch-thumb" aria-hidden="true" />
          <span className="canvas-switch-text">{draft.enabled ? "On" : "Off"}</span>
        </button>
      </div>
      <p id={`${id}-hint`} className="canvas-note">{OFF_CONSEQUENCE[node.kind]}</p>
    </div>
  );
}

function IterationsStepper({ node, limit, draft, disabled, onChange }: {
  node: AgentNode; limit: number; draft: Draft; disabled: boolean; onChange: (d: Draft) => void;
}) {
  const id = `canvas-iters-${node.name}`;
  // A cleared field is held as NaN, so it stays empty while typing and blocks Save until filled.
  const value = Number.isNaN(draft.maxIters) ? "" : draft.maxIters ?? node.max_iters ?? 1;
  return (
    <div className="canvas-setting">
      <label htmlFor={id} className="canvas-setting-label">Max tool iterations</label>
      <input id={id} type="number" className="canvas-stepper" min={1} max={limit} step={1}
             value={value} disabled={disabled} aria-describedby={`${id}-hint`}
             onChange={(e) => {
               onChange({ ...draft, maxIters: e.target.valueAsNumber });
             }} />
      <p id={`${id}-hint`} className="canvas-note">
        From 1 to {limit}; the default is {node.max_iters}. Each iteration is one model round, and
        the last must be the answer itself: a limit too low for a question marks its answer as
        possibly incomplete.
      </p>
    </div>
  );
}

/**
 * The inspector's Settings tab (P83): the max-tool-iterations stepper and the Enabled switch where
 * the agent allows them, each saved like any other edit; keywords and timeouts stay read-only.
 */
export function SettingsPanel({ node, draft, disabled, onChange }: {
  node: AgentNode; draft: Draft; disabled: boolean; onChange: (d: Draft) => void;
}) {
  const limit = node.max_iters_limit;
  return (
    <div className="canvas-section">
      {node.enabled_editable && (
        <EnabledSwitch node={node} draft={draft} disabled={disabled} onChange={onChange} />
      )}
      {limit != null && (
        <IterationsStepper node={node} limit={limit} draft={draft} disabled={disabled}
                           onChange={onChange} />
      )}
      <ReadOnlyRows node={node} editableIters={limit != null} />
    </div>
  );
}
