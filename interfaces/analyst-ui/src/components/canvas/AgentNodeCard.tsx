import type { AgentNode } from "../../types";

const KIND_LABEL: Record<AgentNode["kind"], string> = {
  orchestrator: "Orchestrator",
  specialist: "Specialist",
  evaluator: "Evaluator",
};

export function kindLabel(kind: AgentNode["kind"]): string {
  return KIND_LABEL[kind];
}

export function modelLabel(node: AgentNode): string {
  return node.default_model ?? "not configured";
}

/** One agent in the tree: a toggle button whose accessible name states label, kind and model. */
export function AgentNodeCard({
  node,
  selected,
  onSelect,
}: {
  node: AgentNode;
  selected: boolean;
  onSelect: (name: string) => void;
}) {
  const toolCount = node.tools.length;
  return (
    <button
      type="button"
      className={`canvas-node canvas-node-${node.kind}${selected ? " selected" : ""}`}
      data-node={node.name}
      aria-pressed={selected}
      aria-label={`${node.label}, ${kindLabel(node.kind)}, model ${modelLabel(node)}`}
      onClick={() => onSelect(node.name)}
    >
      <span className="canvas-node-head">
        <span className="canvas-node-label">{node.label}</span>
        <span className="canvas-node-kind">{kindLabel(node.kind)}</span>
      </span>
      <span className="canvas-node-model mono">{modelLabel(node)}</span>
      <span className="canvas-node-tools">
        {toolCount === 0 ? "No tools" : `${toolCount} tool${toolCount === 1 ? "" : "s"}`}
      </span>
    </button>
  );
}
