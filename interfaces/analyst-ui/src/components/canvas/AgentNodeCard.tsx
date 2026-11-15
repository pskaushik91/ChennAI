import type { AgentNode } from "../../types";

const KIND_LABEL: Record<AgentNode["kind"], string> = {
  orchestrator: "Orchestrator",
  specialist: "Specialist",
  evaluator: "Evaluator",
};

export function kindLabel(kind: AgentNode["kind"]): string {
  return KIND_LABEL[kind];
}

/**
 * One agent in the tree: a toggle button whose accessible name states label, kind, model and any
 * edit state. `model` is what the agent answers with now (a saved, still-allowed model, else the
 * default). Edit markers are blue (P81): amber, red and gray stay reserved for risk.
 */
export function AgentNodeCard({
  node,
  model,
  selected,
  unsaved,
  onSelect,
}: {
  node: AgentNode;
  model: string | null;
  selected: boolean;
  unsaved: boolean;
  onSelect: (name: string) => void;
}) {
  const toolCount = node.tools.length;
  const shown = model ?? "not configured";
  const state = [node.modified && "edited", unsaved && "unsaved changes"].filter(Boolean).join(", ");
  return (
    <button
      type="button"
      className={`canvas-node canvas-node-${node.kind}${selected ? " selected" : ""}`}
      data-node={node.name}
      aria-pressed={selected}
      aria-label={`${node.label}, ${kindLabel(node.kind)}, model ${shown}${state ? `, ${state}` : ""}`}
      onClick={() => onSelect(node.name)}
    >
      <span className="canvas-node-head">
        <span className="canvas-node-label">{node.label}</span>
        <span className="canvas-node-kind">{kindLabel(node.kind)}</span>
      </span>
      <span className="canvas-node-model mono">{shown}</span>
      <span className="canvas-node-foot">
        <span className="canvas-node-tools">
          {toolCount === 0 ? "No tools" : `${toolCount} tool${toolCount === 1 ? "" : "s"}`}
        </span>
        {node.modified && (
          <span className="canvas-marker" aria-hidden="true">
            <i className="canvas-dot" />Edited
          </span>
        )}
        {unsaved && <span className="canvas-marker canvas-marker-unsaved" aria-hidden="true">Unsaved</span>}
      </span>
    </button>
  );
}
