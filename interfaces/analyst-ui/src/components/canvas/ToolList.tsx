import type { ToolInfo } from "../../types";

const KIND_HEADING: Record<ToolInfo["kind"], string> = {
  gateway: "Data tools (MCP gateway)",
  runtime: "Runtime tools",
  knowledge: "Knowledge tools (Atlatica)",
};
const KIND_ORDER: ToolInfo["kind"][] = ["gateway", "runtime", "knowledge"];

/** An agent's tools, grouped by kind and then by source system. Read-only by design. */
export function ToolList({ tools }: { tools: ToolInfo[] }) {
  return (
    <div className="canvas-tools">
      <p className="canvas-note">Read-only: tool access is fixed by the platform.</p>
      {tools.length === 0 && <p className="canvas-empty">This agent calls no tools.</p>}
      {KIND_ORDER.filter((k) => tools.some((t) => t.kind === k)).map((kind) => {
        const ofKind = tools.filter((t) => t.kind === kind);
        const sources = Array.from(new Set(ofKind.map((t) => t.source_system ?? "")));
        return (
          <section key={kind} className="canvas-section">
            <h4 className="canvas-section-label">{KIND_HEADING[kind]}</h4>
            {sources.map((source) => (
              <div key={source || "none"} className="canvas-tool-group">
                {source && <h5 className="canvas-tool-source">{source}</h5>}
                <ul className="canvas-tool-list">
                  {ofKind.filter((t) => (t.source_system ?? "") === source).map((t) => (
                    <li key={t.name}>
                      <code className="canvas-tool-name">{t.name}</code>
                      {t.description && <span className="canvas-tool-desc">{t.description}</span>}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </section>
        );
      })}
    </div>
  );
}
