import { useRef, useState } from "react";
import type { KeyboardEvent, ReactNode } from "react";

import type { AgentNode } from "../../types";
import { kindLabel } from "./AgentNodeCard";
import { PromptView } from "./PromptView";
import { ToolList } from "./ToolList";

const TABS = [
  { id: "model", label: "Model" },
  { id: "prompt", label: "Prompt" },
  { id: "tools", label: "Tools" },
  { id: "settings", label: "Settings" },
] as const;
type TabId = (typeof TABS)[number]["id"];

function ModelTab({ node, selectable }: { node: AgentNode; selectable: string[] }) {
  return (
    <div className="canvas-section">
      <h4 className="canvas-section-label">Default model</h4>
      <p className="canvas-model mono">{node.default_model ?? "Not configured"}</p>
      {node.model_editable ? (
        <>
          <h4 className="canvas-section-label">Models this deployment allows</h4>
          <ul className="canvas-model-list">
            {selectable.map((m) => (
              <li key={m} className="mono">
                {m}
                {m === node.default_model && <span className="canvas-tag">Default</span>}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p className="canvas-note">
          View only — the evaluator runs on its own provider, so no model audits its own answers.
        </p>
      )}
    </div>
  );
}

function SettingsTab({ node }: { node: AgentNode }) {
  const rows: [string, ReactNode][] = [
    ["Routing keywords", node.keywords.length ? node.keywords.join(", ") : "None — not routed by keyword"],
    ["Max tool iterations", node.max_iters ?? "Not applicable"],
    ["Timeout", node.timeout_seconds != null ? `${node.timeout_seconds} s` : "Not applicable"],
  ];
  return (
    <div className="canvas-section">
      <p className="canvas-note">Read-only settings.</p>
      <dl className="canvas-settings">
        {rows.map(([term, value]) => (
          <div key={term}>
            <dt>{term}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/** The selected agent's details, as ARIA tabs (the AboutHub keyboard model). */
export function AgentInspector({ node, selectable }: { node: AgentNode | null; selectable: string[] }) {
  const [tab, setTab] = useState<TabId>("model");
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  if (!node) {
    return (
      <aside className="canvas-inspector canvas-inspector-empty" aria-label="Agent details">
        <p>Select an agent to see its model, prompt, tools and settings.</p>
      </aside>
    );
  }

  const onKeyDown = (i: number) => (e: KeyboardEvent) => {
    let next = i;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") next = (i + 1) % TABS.length;
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = (i - 1 + TABS.length) % TABS.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = TABS.length - 1;
    else return;
    e.preventDefault();
    setTab(TABS[next].id);
    tabRefs.current[next]?.focus();
  };

  const panels: Record<TabId, ReactNode> = {
    model: <ModelTab node={node} selectable={selectable} />,
    prompt: <PromptView node={node} />,
    tools: <ToolList tools={node.tools} />,
    settings: <SettingsTab node={node} />,
  };

  return (
    <aside className="canvas-inspector" aria-label={`${node.label} details`}>
      <header className="canvas-inspector-head">
        <h3 className="canvas-inspector-title">{node.label}</h3>
        <span className="canvas-node-kind">{kindLabel(node.kind)}</span>
        <p className="canvas-inspector-purpose">{node.purpose}</p>
      </header>
      <div className="hub-tabs canvas-tabs" role="tablist" aria-label={`${node.label} sections`}>
        {TABS.map((t, i) => (
          <button
            key={t.id}
            ref={(el) => { tabRefs.current[i] = el; }}
            role="tab"
            type="button"
            id={`canvas-tab-${t.id}`}
            aria-selected={t.id === tab}
            aria-controls={`canvas-panel-${t.id}`}
            tabIndex={t.id === tab ? 0 : -1}
            className={`hub-tab ${t.id === tab ? "active" : ""}`.trim()}
            onClick={() => setTab(t.id)}
            onKeyDown={onKeyDown(i)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div
        className="canvas-panel"
        role="tabpanel"
        id={`canvas-panel-${tab}`}
        aria-labelledby={`canvas-tab-${tab}`}
        tabIndex={0}
      >
        {panels[tab]}
      </div>
    </aside>
  );
}
