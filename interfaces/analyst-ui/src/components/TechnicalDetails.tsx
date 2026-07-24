import { useEffect, useState } from "react";
import type { ArchBlock } from "./architecture";
import { ArchDetailPanel, ArchNode } from "./SystemArchitecture";
import { TECH_LAYERS, TECH_PLATFORM_NOTE } from "./techstack";

/**
 * Technical Details overlay: a top-down flowchart of the ChennAI TECH STACK
 * (Chat UI → API/orchestration → sub-agents → MCP gateway → data & knowledge layer), with the same
 * hover detail panel and styling as the System Architecture overlay. Documentation only.
 */
export function TechnicalDetails({ onClose, embedded }: { onClose?: () => void; embedded?: boolean }) {
  const [active, setActive] = useState<ArchBlock | null>(null);

  useEffect(() => {
    if (embedded) return; // when embedded in the About hub, the hub owns Escape/close.
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, embedded]);

  const body = (
    <div className="arch-body">
      <div className="arch-flow">
        <div className="arch-flow-inner">
          {TECH_LAYERS.map((layer, i) => {
            const multi = layer.blocks.length > 1;
            return (
              <div className="arch-layer" key={layer.id}>
                <span className="arch-layer-title">{layer.title}</span>
                <div className={`arch-row ${multi ? "arch-row-multi" : ""}`.trim()}>
                  {layer.blocks.map((b) => (
                    <ArchNode key={b.id} block={b} active={active?.id === b.id} onActivate={setActive} />
                  ))}
                </div>
                {i < TECH_LAYERS.length - 1 && <span className="arch-connector" aria-hidden="true" />}
              </div>
            );
          })}
          <p className="arch-flow-note">{TECH_PLATFORM_NOTE}</p>
        </div>
      </div>

      <ArchDetailPanel
        detail={active}
        hint="Hover or focus any block to see the frameworks, libraries, and techniques it uses."
      />
    </div>
  );

  if (embedded) return body;

  return (
    <div className="arch-overlay" role="dialog" aria-modal="true" aria-label="Technical details"
         onClick={onClose}>
      <div className="arch-modal" onClick={(e) => e.stopPropagation()}>
        <header className="arch-head">
          <div>
            <h2 className="arch-title">Technical Details</h2>
            <p className="arch-sub">
              How ChennAI is built — hover any block for the tech behind it. All data is fictional
              demo material.
            </p>
          </div>
          <button className="arch-close" onClick={onClose} aria-label="Close technical details">
            ×
          </button>
        </header>
        {body}
      </div>
    </div>
  );
}
