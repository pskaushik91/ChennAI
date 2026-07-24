import { useEffect, useState } from "react";
import type { ArchBlock } from "./architecture";
import { ArchDetailPanel, ArchNode } from "./SystemArchitecture";
import { GROUNDING_LAYERS, GROUNDING_NOTE } from "./grounding";

/**
 * Data Grounding overlay: a top-down flowchart of HOW ChennAI keeps every figure rooted in real
 * underlying-system data and does not hallucinate — framed as the lifecycle of one question
 * (understand → fetch → reason → answer). Same hover detail panel and styling as the System
 * Architecture / Technical Details overlays. Documentation only.
 */
export function DataGrounding({ onClose, embedded }: { onClose?: () => void; embedded?: boolean }) {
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
      <div className="arch-flow arch-flow-steps">
        <div className="arch-flow-inner">
          {GROUNDING_LAYERS.map((layer, i) => {
            const multi = layer.blocks.length > 1;
            // The stage title carries a leading "N · " — render that ordinal as a numbered step
            // badge so the four stages read as an explicit 1 → 2 → 3 → 4 lifecycle, independent
            // of the phase-band colors.
            const stageLabel = layer.title.replace(/^\d+\s*·\s*/, "");
            return (
              <div className="arch-layer" key={layer.id}>
                <span className="arch-layer-title">
                  <span className="arch-step-badge" aria-label={`Stage ${i + 1}`}>{i + 1}</span>
                  {stageLabel}
                </span>
                <div className={`arch-row ${multi ? "arch-row-multi" : ""}`.trim()}>
                  {layer.blocks.map((b) => (
                    <ArchNode key={b.id} block={b} active={active?.id === b.id} onActivate={setActive} />
                  ))}
                </div>
                {i < GROUNDING_LAYERS.length - 1 && <span className="arch-connector" aria-hidden="true" />}
              </div>
            );
          })}
          <p className="arch-flow-note">{GROUNDING_NOTE}</p>
        </div>
      </div>

      <ArchDetailPanel
        detail={active}
        hint="Hover or focus any block to see the principle and how it's enforced in code."
      />
    </div>
  );

  if (embedded) return body;

  return (
    <div className="arch-overlay" role="dialog" aria-modal="true" aria-label="Data grounding"
         onClick={onClose}>
      <div className="arch-modal" onClick={(e) => e.stopPropagation()}>
        <header className="arch-head">
          <div>
            <h2 className="arch-title">Data Grounding</h2>
            <p className="arch-sub">
              How ChennAI keeps every answer rooted in real system data — hover any block for the
              mechanism behind it. All data is fictional demo material.
            </p>
          </div>
          <button className="arch-close" onClick={onClose} aria-label="Close data grounding">
            ×
          </button>
        </header>
        {body}
      </div>
    </div>
  );
}
