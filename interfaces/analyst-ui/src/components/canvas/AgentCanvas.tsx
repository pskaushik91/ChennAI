import { useRef, useState } from "react";

import { useAgentCanvas } from "../../hooks/useAgentCanvas";
import { useFocusTrap } from "../../hooks/useFocusTrap";
import { AgentInspector } from "./AgentInspector";
import { CanvasTree } from "./CanvasTree";
import "./canvas.css";

/**
 * Agent Canvas (Phase 1, read-only): the orchestrator, the six specialists and the grounding
 * evaluator as a tree, with an inspector for the selected agent's model, prompt, tools and
 * settings. Reads GET /api/v1/agents only. Pass a stable `onClose`: the focus trap re-runs when
 * it changes.
 */
export function AgentCanvas({ onClose }: { onClose: () => void }) {
  const { canvas, status, error, reload } = useAgentCanvas();
  const [selected, setSelected] = useState<string | null>(null);
  const modalRef = useRef<HTMLDivElement>(null);
  useFocusTrap(modalRef, onClose);

  const node = canvas?.nodes.find((n) => n.name === selected) ?? null;

  return (
    <div className="arch-overlay" onClick={onClose}>
      <div
        ref={modalRef}
        className="arch-modal canvas-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="agent-canvas-title"
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
      >
        <header className="arch-head">
          <div>
            <h2 className="arch-title" id="agent-canvas-title">Agent Canvas</h2>
            <p className="arch-sub">
              How ChennAI's agents are configured — select one to see its model, prompt and tools.
              View only.
            </p>
          </div>
          <button className="arch-close" onClick={onClose} aria-label="Close agent canvas">
            ×
          </button>
        </header>
        {status === "loading" && (
          <p className="canvas-state" role="status">Loading agents…</p>
        )}
        {status === "error" && (
          <div className="canvas-state" role="alert">
            <p>{error ?? "The agent configuration is unavailable."}</p>
            <button type="button" className="topbar-btn" onClick={reload}>Retry</button>
          </div>
        )}
        {status === "ready" && canvas && (
          <div className="canvas-body">
            <CanvasTree nodes={canvas.nodes} selected={selected} onSelect={setSelected} />
            <AgentInspector node={node} selectable={canvas.selectable_models} />
          </div>
        )}
      </div>
    </div>
  );
}
