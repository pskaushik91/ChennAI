import { useRef, useState } from "react";
import type { KeyboardEvent, ReactNode } from "react";

import type { AgentNode } from "../../types";
import { kindLabel } from "./AgentNodeCard";
import { type Draft, draftFrom, draftProblems, isDirty } from "./draft";
import { ModelPicker } from "./ModelPicker";
import { PromptEditor } from "./PromptEditor";
import { SaveBar } from "./SaveBar";
import { ToolList } from "./ToolList";

const TABS = [
  { id: "model", label: "Model" },
  { id: "prompt", label: "Prompt" },
  { id: "tools", label: "Tools" },
  { id: "settings", label: "Settings" },
] as const;
type TabId = (typeof TABS)[number]["id"];

/** What the inspector needs to edit one agent; owned by `AgentCanvas` and its hook. */
export interface Editing {
  selectable: string[];
  writable: boolean;
  busy: boolean;
  draft: Draft | undefined;
  setDraft: (draft: Draft) => void;
  onSave: () => void;
  onDiscard: () => void;
  onReset: () => void;
}

function ModelTab({ node, editing, draft }: { node: AgentNode; editing: Editing; draft: Draft }) {
  if (!node.model_editable) {
    return (
      <div className="canvas-section">
        <h4 className="canvas-section-label">Model</h4>
        <p className="canvas-model mono">{node.default_model ?? "Not configured"}</p>
        <p className="canvas-note">
          View only — the evaluator runs on its own provider, so no model audits its own answers.
        </p>
      </div>
    );
  }
  return (
    <ModelPicker node={node} selectable={editing.selectable} draft={draft}
                 disabled={!editing.writable || editing.busy} onChange={editing.setDraft} />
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

function Tabs({ node, tab, setTab }: { node: AgentNode; tab: TabId; setTab: (t: TabId) => void }) {
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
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
  return (
    <div className="hub-tabs canvas-tabs" role="tablist" aria-label={`${node.label} sections`}>
      {TABS.map((t, i) => (
        <button
          key={t.id}
          ref={(el) => { tabRefs.current[i] = el; }}
          role="tab"
          type="button"
          id={`canvas-tab-${t.id}`}
          aria-selected={t.id === tab}
          aria-controls="canvas-panel"
          tabIndex={t.id === tab ? 0 : -1}
          className={`hub-tab ${t.id === tab ? "active" : ""}`.trim()}
          onClick={() => setTab(t.id)}
          onKeyDown={onKeyDown(i)}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

/** The selected agent's details and, where the agent allows it, its editor (P81). */
export function AgentInspector({ node, editing }: { node: AgentNode | null; editing: Editing }) {
  const [tab, setTab] = useState<TabId>("model");

  if (!node) {
    return (
      <aside className="canvas-inspector canvas-inspector-empty" aria-label="Agent details">
        <p>Select an agent to see its model, prompt, tools and settings.</p>
      </aside>
    );
  }

  const draft = editing.draft ?? draftFrom(node);
  const disabled = !editing.writable || editing.busy;
  const dirty = isDirty(node, editing.draft);
  const panels: Record<TabId, ReactNode> = {
    model: <ModelTab node={node} editing={editing} draft={draft} />,
    prompt: <PromptEditor node={node} draft={draft} disabled={disabled} onChange={editing.setDraft} />,
    tools: <ToolList tools={node.tools} />,
    settings: <SettingsTab node={node} />,
  };

  return (
    <aside className="canvas-inspector" aria-label={`${node.label} details`}>
      <header className="canvas-inspector-head">
        <h3 className="canvas-inspector-title">{node.label}</h3>
        <span className="canvas-node-kind">{kindLabel(node.kind)}</span>
        {node.modified && editing.writable && (
          <button type="button" className="canvas-link-btn canvas-reset" disabled={editing.busy}
                  onClick={editing.onReset}>
            Reset to default
          </button>
        )}
        <p className="canvas-inspector-purpose">{node.purpose}</p>
      </header>
      <Tabs node={node} tab={tab} setTab={setTab} />
      <div className="canvas-panel" role="tabpanel" id="canvas-panel"
           aria-labelledby={`canvas-tab-${tab}`} tabIndex={0}>
        {panels[tab]}
      </div>
      {dirty && (
        <SaveBar problems={draftProblems(node, draft)} busy={editing.busy}
                 onSave={editing.onSave} onDiscard={editing.onDiscard} />
      )}
    </aside>
  );
}
