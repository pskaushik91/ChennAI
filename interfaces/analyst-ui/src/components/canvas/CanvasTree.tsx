import { useLayoutEffect, useRef, useState } from "react";

import type { AgentNode } from "../../types";
import { AgentNodeCard } from "./AgentNodeCard";
import { effectiveModel } from "./draft";

interface Links {
  width: number;
  height: number;
  tree: string[]; // orthogonal elbows, orchestrator → each specialist
  audit: { d: string; lx: number; ly: number } | null; // dashed orchestrator ↔ evaluator link
}

type Box = { left: number; right: number; top: number; bottom: number; cx: number; cy: number };

function boxOf(el: Element, origin: DOMRect): Box {
  const r = el.getBoundingClientRect();
  const left = r.left - origin.left;
  const top = r.top - origin.top;
  return { left, top, right: left + r.width, bottom: top + r.height,
           cx: left + r.width / 2, cy: top + r.height / 2 };
}

function measure(root: HTMLElement): Links | null {
  const origin = root.getBoundingClientRect();
  const orchEl = root.querySelector('[data-node-kind="orchestrator"] > .canvas-node');
  if (!orchEl) return null;
  const orch = boxOf(orchEl, origin);
  const specs = Array.from(root.querySelectorAll(".canvas-specialists .canvas-node"))
    .map((el) => boxOf(el, origin));
  // One horizontal bus per row of specialists, joined by a vertical spine from the orchestrator.
  // The grid keeps the orchestrator's centre in a column gap, so the spine never crosses a card.
  const tree: string[] = [];
  const rows = new Map<number, Box[]>();
  for (const s of specs) {
    const key = Math.round(s.top);
    rows.set(key, [...(rows.get(key) ?? []), s]);
  }
  // Stacked (narrow) layout: the evaluator sits between the orchestrator and the specialists, so
  // the first bus is drawn below it — halfway from the orchestrator it would hide behind that card.
  const evalEl = root.querySelector('[data-node-kind="evaluator"] .canvas-node');
  const ev = evalEl ? boxOf(evalEl, origin) : null;
  let prevBottom = ev && ev.top >= orch.bottom ? ev.bottom : orch.bottom;
  let lastBus: number | null = null;
  for (const [top, row] of [...rows.entries()].sort((a, b) => a[0] - b[0])) {
    const busY = prevBottom + (top - prevBottom) / 2;
    const xs = row.map((s) => s.cx);
    tree.push(`M ${Math.min(...xs, orch.cx)} ${busY} H ${Math.max(...xs, orch.cx)}`);
    for (const s of row) tree.push(`M ${s.cx} ${busY} V ${s.top}`);
    prevBottom = Math.max(...row.map((s) => s.bottom));
    lastBus = busY;
  }
  if (lastBus !== null) tree.unshift(`M ${orch.cx} ${orch.bottom} V ${lastBus}`);
  let audit: Links["audit"] = null;
  if (ev) {
    audit = ev.left >= orch.right
      ? { d: `M ${orch.right} ${orch.cy} H ${ev.left}`, lx: (orch.right + ev.left) / 2, ly: orch.cy - 6 }
      : { d: `M ${orch.right} ${orch.cy} H ${ev.cx} V ${ev.top}`, lx: ev.cx + 8, ly: (orch.cy + ev.top) / 2 };
  }
  return { width: origin.width, height: origin.height, tree, audit };
}

/**
 * The agent hierarchy: the orchestrator over its six specialists, with the grounding evaluator
 * beside it. Structure for assistive tech is the nested list; the connectors are one decorative
 * SVG layer measured from the DOM (the SystemArchitecture technique), recomputed on resize and
 * after fonts settle.
 */
export function CanvasTree({
  nodes,
  selectable,
  selected,
  unsaved,
  onSelect,
}: {
  nodes: AgentNode[];
  selectable: string[];
  selected: string | null;
  unsaved: string[];
  onSelect: (name: string) => void;
}) {
  const rootRef = useRef<HTMLDivElement>(null);
  const [links, setLinks] = useState<Links | null>(null);
  const orchestrator = nodes.find((n) => n.kind === "orchestrator");
  const evaluator = nodes.find((n) => n.kind === "evaluator");
  const specialists = nodes.filter((n) => n.kind === "specialist");

  useLayoutEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const compute = () => setLinks(measure(root));
    compute();
    // ResizeObserver isn't present in every environment (e.g. jsdom under tests).
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(compute) : null;
    ro?.observe(root);
    window.addEventListener("resize", compute);
    (document as { fonts?: { ready?: Promise<unknown> } }).fonts?.ready?.then(compute).catch(() => {});
    return () => {
      ro?.disconnect();
      window.removeEventListener("resize", compute);
    };
  }, [nodes]);

  const card = (n: AgentNode) => (
    <AgentNodeCard node={n} model={effectiveModel(n, selectable)} selected={selected === n.name}
                   unsaved={unsaved.includes(n.name)} onSelect={onSelect} />
  );

  return (
    <div className="canvas-tree" ref={rootRef}>
      {links && (
        <svg className="canvas-links" aria-hidden="true" width={links.width} height={links.height}>
          {links.tree.map((d) => <path key={d} d={d} className="canvas-link" />)}
          {links.audit && (
            <>
              <path d={links.audit.d} className="canvas-link canvas-link-audit" />
              <text x={links.audit.lx} y={links.audit.ly} className="canvas-link-label"
                    textAnchor="middle">audits</text>
            </>
          )}
        </svg>
      )}
      <ul className="canvas-root" aria-label="Agent hierarchy">
        {orchestrator && (
          <li className="canvas-orchestrator" data-node-kind="orchestrator">
            {card(orchestrator)}
            <ul className="canvas-specialists" aria-label="Specialists">
              {specialists.map((n) => <li key={n.name}>{card(n)}</li>)}
            </ul>
          </li>
        )}
        {evaluator && (
          <li className="canvas-evaluator" data-node-kind="evaluator">{card(evaluator)}</li>
        )}
      </ul>
    </div>
  );
}
