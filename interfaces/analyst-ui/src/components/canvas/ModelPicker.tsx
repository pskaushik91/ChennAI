import type { AgentNode } from "../../types";
import type { Draft } from "./draft";

/**
 * The model an agent answers with, chosen from this deployment's allowlist (P81, replacing the
 * per-request Models pane of P29). Native radios: arrow keys and labels come for free. A saved
 * model that the allowlist no longer contains is named, because the agent silently runs on its
 * default instead.
 */
export function ModelPicker({
  node,
  selectable,
  draft,
  disabled,
  onChange,
}: {
  node: AgentNode;
  selectable: string[];
  draft: Draft;
  disabled: boolean;
  onChange: (draft: Draft) => void;
}) {
  const current = draft.model ?? node.default_model;
  const saved = node.override?.model;
  const invalid = saved && !selectable.includes(saved) ? saved : null;
  return (
    <fieldset className="canvas-section canvas-fieldset" disabled={disabled}>
      <legend className="canvas-section-label">Model</legend>
      {invalid && (
        <p className="canvas-note canvas-invalid" role="note">
          The saved model <span className="mono">{invalid}</span> is no longer allowed, so this
          agent runs on its default.
        </p>
      )}
      <div className="canvas-radios">
        {selectable.map((m) => (
          <label key={m} className={`canvas-radio${m === current ? " selected" : ""}`}>
            <input
              type="radio"
              name={`model-${node.name}`}
              value={m}
              checked={m === current}
              disabled={disabled}
              onChange={() => onChange({ ...draft, model: m === node.default_model ? null : m })}
            />
            <span className="mono">{m}</span>
            {m === node.default_model && <span className="canvas-tag">Default</span>}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
