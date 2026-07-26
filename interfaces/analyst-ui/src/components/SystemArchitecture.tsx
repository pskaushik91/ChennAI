import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ArchBlock } from "./architecture";
import { ARCH_LAYERS, ATLATICA_BLOCK } from "./architecture";

interface IngestLink {
  d: string;
  lx: number;
  ly: number;
}

/**
 * System Architecture overlay: a top-down flowchart of ChennAI's layers
 * (Chat UI → Orchestrator → sub-agents → MCP gateway → source systems), with a live
 * detail panel that updates as the user hovers or keyboard-focuses any block. Documentation
 * only — reads nothing from the backend.
 */
export function SystemArchitecture({ onClose, embedded }: { onClose?: () => void; embedded?: boolean }) {
  const [active, setActive] = useState<ArchBlock | null>(null);
  const flowRef = useRef<HTMLDivElement>(null);
  // Dotted "ingests" link: Atlatica's knowledge graph is built (offline) from Atlas/Lineage, so we
  // draw Atlas → Atlatica. Positions are measured from the real DOM so it tracks the responsive
  // layout; recomputed on resize and after fonts settle.
  const [link, setLink] = useState<IngestLink | null>(null);

  useEffect(() => {
    if (embedded) return; // when embedded in the About hub, the hub owns Escape/close.
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, embedded]);

  useLayoutEffect(() => {
    const flow = flowRef.current;
    if (!flow) return;
    const compute = () => {
      const atlatica = flow.querySelector('[data-block-id="atlatica"]');
      const atlas = flow.querySelector('[data-block-id="svc-atlas-lineage"]');
      if (!atlatica || !atlas) {
        setLink(null);
        return;
      }
      const fr = flow.getBoundingClientRect();
      const ar = atlatica.getBoundingClientRect();
      const sr = atlas.getBoundingClientRect();
      // Atlatica bottom-centre (consumer) and Atlas top-centre (source), relative to the flow.
      const ax = ar.left + ar.width / 2 - fr.left;
      const ay = ar.bottom - fr.top;
      const sx = sr.left + sr.width / 2 - fr.left;
      const sy = sr.top - fr.top;
      const dy = sy - ay;
      // Smooth curve from Atlas up to Atlatica (arrowhead lands on Atlatica).
      const d = `M ${sx} ${sy} C ${sx} ${sy - dy * 0.45}, ${ax} ${ay + dy * 0.45}, ${ax} ${ay}`;
      setLink({ d, lx: (ax + sx) / 2, ly: (ay + sy) / 2 });
    };
    compute();
    // ResizeObserver isn't present in every environment (e.g. jsdom under tests).
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(compute) : null;
    ro?.observe(flow);
    window.addEventListener("resize", compute);
    // Fonts can shift block sizes after first paint.
    (document as any).fonts?.ready?.then(compute).catch(() => {});
    return () => {
      ro?.disconnect();
      window.removeEventListener("resize", compute);
    };
  }, []);

  const detail = active;

  const body = (
        <div className="arch-body">
        <div className="arch-flow">
          <div className="arch-flow-inner" ref={flowRef}>
          <svg className="arch-links" aria-hidden="true">
            <defs>
              <marker id="arch-arrow" markerWidth="8" markerHeight="8" refX="5" refY="3"
                      orient="auto">
                <path d="M0,0 L6,3 L0,6 Z" className="arch-arrowhead" />
              </marker>
            </defs>
            {link && <path d={link.d} className="arch-link-path" markerEnd="url(#arch-arrow)" />}
          </svg>
          {ARCH_LAYERS.map((layer, i) => {
            const multi = layer.blocks.length > 1;
            // A single node above fans OUT to a whole row; a whole row fans IN to a single node
            // below. Rails + per-block stubs make those relationships explicit (not single-file).
            const fanOut = layer.id === "layer-agents" || layer.id === "layer-services";
            const fanIn = layer.id === "layer-agents";
            const rowClass = [
              "arch-row",
              multi ? "arch-row-multi" : "",
              fanOut ? "fan-top" : "",
              fanIn ? "fan-bottom" : "",
            ].join(" ").trim();
            return (
              <div className="arch-layer" key={layer.id}>
                <span className="arch-layer-title">{layer.title}</span>
                {layer.id === "layer-mcp" ? (
                  // The MCP Gateway stays on the main spine; Atlatica Retrieval hangs off to the
                  // side as a parallel knowledge service the agents also consult (dashed branch).
                  <div className="arch-row arch-row-gateway">
                    <span className="arch-gateway-spacer" aria-hidden="true" />
                    <ArchNode
                      block={layer.blocks[0]}
                      active={active?.id === layer.blocks[0].id}
                      onActivate={setActive}
                    />
                    <div className="arch-gateway-side">
                      <span className="arch-side-dash" aria-hidden="true" />
                      <ArchNode
                        block={ATLATICA_BLOCK}
                        active={active?.id === ATLATICA_BLOCK.id}
                        onActivate={setActive}
                        aside
                      />
                    </div>
                  </div>
                ) : (
                  <div className={rowClass}>
                    {layer.blocks.map((b) => (
                      <ArchNode key={b.id} block={b} active={active?.id === b.id} onActivate={setActive} />
                    ))}
                  </div>
                )}
                {i < ARCH_LAYERS.length - 1 && <span className="arch-connector" aria-hidden="true" />}
              </div>
            );
          })}
          {link && (
            <span className="arch-link-label" style={{ left: link.lx, top: link.ly }}>
              ingests
            </span>
          )}
          </div>
        </div>

        <ArchDetailPanel detail={detail} />
        </div>
  );

  if (embedded) return body;

  return (
    <div className="arch-overlay" role="dialog" aria-modal="true" aria-label="System architecture"
         onClick={onClose}>
      <div className="arch-modal" onClick={(e) => e.stopPropagation()}>
        <header className="arch-head">
          <div>
            <h2 className="arch-title">System Architecture</h2>
            <p className="arch-sub">
              How ChennAI answers a question — hover any block for details. All data is fictional
              demo material.
            </p>
          </div>
          <button className="arch-close" onClick={onClose} aria-label="Close system architecture">
            ×
          </button>
        </header>
        {body}
      </div>
    </div>
  );
}

/** The live detail pane shared by the System Architecture and Technical Details overlays. */
export function ArchDetailPanel({
  detail,
  hint = "Hover or focus any block to see what it is, what it does, and the tools or endpoints it exposes.",
}: {
  detail: ArchBlock | null;
  hint?: string;
}) {
  return (
    // aria-live announces the hovered/focused block. The inner scroll box is absolutely positioned so
    // its (hover-varying) content height never grows the flex row — the modal height stays fixed to the
    // flowchart column, so hovering different blocks can't make the modal jump up/down. tabindex=0 lives
    // on that scroller (the actual scrollable region) so keyboard users can scroll it when content
    // overflows (axe scrollable-region-focusable).
    <aside className="arch-detail" aria-live="polite" aria-label="Block details">
      <div className="arch-detail-scroll" tabIndex={0}>
        {detail ? (
          <>
            <div className="arch-detail-head">
              <span className="arch-detail-name">{detail.label}</span>
              {detail.chip && <span className={`arch-chip accent-${detail.accent ?? "neutral"}`}>{detail.chip}</span>}
            </div>
            <p className="arch-detail-summary">{detail.summary}</p>
            {detail.detail.map((line, idx) => (
              <p className="arch-detail-line" key={idx}>{line}</p>
            ))}
            {detail.lists?.map((list) => (
              <div className="arch-detail-list" key={list.title}>
                <span className="arch-detail-list-title">{list.title}</span>
                <ul>
                  {list.items.map((it) => (
                    <li key={it}><code>{it}</code></li>
                  ))}
                </ul>
              </div>
            ))}
          </>
        ) : (
          <p className="arch-detail-hint">{hint}</p>
        )}
      </div>
    </aside>
  );
}

export function ArchNode({
  block,
  active,
  onActivate,
  aside,
}: {
  block: ArchBlock;
  active: boolean;
  onActivate: (b: ArchBlock) => void;
  aside?: boolean;
}) {
  return (
    <button
      type="button"
      className={`arch-node accent-${block.accent ?? "neutral"} ${active ? "active" : ""} ${aside ? "arch-node-aside" : ""}`}
      data-block-id={block.id}
      onMouseEnter={() => onActivate(block)}
      onFocus={() => onActivate(block)}
      aria-label={`${block.label}: ${block.summary}`}
    >
      <span className="arch-node-label">{block.label}</span>
      {block.chip && <span className="arch-node-chip">{block.chip}</span>}
    </button>
  );
}
