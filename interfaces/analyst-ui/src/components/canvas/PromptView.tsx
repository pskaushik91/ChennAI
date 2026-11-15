import type { AgentNode } from "../../types";

/** The prompt, one labelled block per section, then the guardrails that are always applied. */
export function PromptView({ node }: { node: AgentNode }) {
  return (
    <div className="canvas-prompt">
      {node.prompt_sections.map((s) => (
        <section key={s.id} className="canvas-section" aria-labelledby={`prompt-${node.name}-${s.id}`}>
          <h4 id={`prompt-${node.name}-${s.id}`} className="canvas-section-label">
            {s.label}
            {!s.editable && <span className="canvas-tag">View only</span>}
          </h4>
          <p className="canvas-section-text">{s.text.trim()}</p>
        </section>
      ))}
      {node.locked_rules.length > 0 && (
        <section className="canvas-section" aria-labelledby={`guardrails-${node.name}`}>
          <h4 id={`guardrails-${node.name}`} className="canvas-section-label">
            Platform guardrails — always applied
          </h4>
          <ul className="canvas-rules">
            {node.locked_rules.map((rule) => <li key={rule}>{rule}</li>)}
          </ul>
        </section>
      )}
    </div>
  );
}
