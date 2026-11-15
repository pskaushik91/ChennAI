import type { AgentNode, PromptSection } from "../../types";
import type { Draft } from "./draft";

function Counter({ used, max, id }: { used: number; max: number; id: string }) {
  const over = used > max;
  return (
    <span id={id} className={`canvas-counter${over ? " over" : ""}`}>
      {used} / {max}
      {over && ` — ${used - max} over the limit`}
    </span>
  );
}

function SectionEditor({
  node,
  section,
  draft,
  disabled,
  onChange,
}: {
  node: AgentNode;
  section: PromptSection;
  draft: Draft;
  disabled: boolean;
  onChange: (draft: Draft) => void;
}) {
  const id = `edit-${node.name}-${section.id}`;
  const value = draft.sections[section.id] ?? section.text.trim();
  const changed = value.trim() !== section.text.trim();
  const setValue = (text: string) =>
    onChange({ ...draft, sections: { ...draft.sections, [section.id]: text } });
  const restore = () => {
    const { [section.id]: _dropped, ...rest } = draft.sections;
    onChange({ ...draft, sections: rest });
  };
  return (
    <div className="canvas-section">
      <div className="canvas-edit-head">
        <label htmlFor={id} className="canvas-section-label">
          {section.label}
          {changed && <span className="canvas-tag">Changed</span>}
        </label>
        {changed && !disabled && (
          <button type="button" className="canvas-link-btn" onClick={restore}>
            Restore default
          </button>
        )}
      </div>
      <textarea
        id={id}
        className="canvas-textarea"
        value={value}
        rows={Math.min(8, Math.max(2, Math.ceil(value.length / 60)))}
        disabled={disabled}
        aria-describedby={`${id}-count`}
        onChange={(e) => setValue(e.target.value)}
      />
      <Counter used={value.trim().length} max={section.max_chars} id={`${id}-count`} />
    </div>
  );
}

function ExtrasEditor({ node, draft, disabled, onChange }: {
  node: AgentNode;
  draft: Draft;
  disabled: boolean;
  onChange: (draft: Draft) => void;
}) {
  const setAt = (i: number, text: string) =>
    onChange({ ...draft, extras: draft.extras.map((x, j) => (j === i ? text : x)) });
  const removeAt = (i: number) => onChange({ ...draft, extras: draft.extras.filter((_, j) => j !== i) });
  const full = draft.extras.length >= node.max_extra_instructions;
  return (
    <div className="canvas-section">
      <h4 className="canvas-section-label">Added instructions</h4>
      <p className="canvas-note">
        Applied after the agent's own rules. Up to {node.max_extra_instructions}, each at most{" "}
        {node.max_extra_instruction_chars} characters.
      </p>
      <ol className="canvas-extras">
        {draft.extras.map((text, i) => {
          const id = `extra-${node.name}-${i}`;
          return (
            <li key={i}>
              <label htmlFor={id} className="visually-hidden">Added instruction {i + 1}</label>
              <input id={id} className="canvas-input" value={text} disabled={disabled}
                     aria-describedby={`${id}-count`} onChange={(e) => setAt(i, e.target.value)} />
              <button type="button" className="canvas-link-btn" disabled={disabled}
                      onClick={() => removeAt(i)} aria-label={`Remove added instruction ${i + 1}`}>
                Remove
              </button>
              <Counter used={text.trim().length} max={node.max_extra_instruction_chars} id={`${id}-count`} />
            </li>
          );
        })}
      </ol>
      <button type="button" className="canvas-secondary" disabled={disabled || full}
              onClick={() => onChange({ ...draft, extras: [...draft.extras, ""] })}>
        Add instruction
      </button>
    </div>
  );
}

/** The prompt editor: editable sections as text areas with live counters, view-only sections as
 *  text, added instructions (specialists), then the guardrails no edit can touch. */
export function PromptEditor({ node, draft, disabled, onChange }: {
  node: AgentNode;
  draft: Draft;
  disabled: boolean;
  onChange: (draft: Draft) => void;
}) {
  return (
    <div className="canvas-prompt">
      {node.prompt_sections.map((s) =>
        s.editable ? (
          <SectionEditor key={s.id} node={node} section={s} draft={draft} disabled={disabled} onChange={onChange} />
        ) : (
          <section key={s.id} className="canvas-section" aria-labelledby={`prompt-${node.name}-${s.id}`}>
            <h4 id={`prompt-${node.name}-${s.id}`} className="canvas-section-label">
              {s.label}
              <span className="canvas-tag">View only</span>
            </h4>
            <p className="canvas-section-text">{s.text.trim()}</p>
          </section>
        ),
      )}
      {node.max_extra_instructions > 0 && (
        <ExtrasEditor node={node} draft={draft} disabled={disabled} onChange={onChange} />
      )}
      {node.locked_rules.length > 0 && (
        <section className="canvas-section" aria-labelledby={`guardrails-${node.name}`}>
          <h4 id={`guardrails-${node.name}`} className="canvas-section-label">
            Platform guardrails — always applied
          </h4>
          <p className="canvas-note">Not editable: these lines are part of every answer this agent writes.</p>
          <ul className="canvas-rules">
            {node.locked_rules.map((rule) => <li key={rule}>{rule}</li>)}
          </ul>
        </section>
      )}
    </div>
  );
}
