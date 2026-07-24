import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { AboutChennAI } from "./AboutChennAI";
import { SystemArchitecture } from "./SystemArchitecture";
import { TechnicalDetails } from "./TechnicalDetails";
import { DataGrounding } from "./DataGrounding";

/**
 * About ChennAI hub: a single window that rolls up the four documentation overlays — About ChennAI,
 * System Architecture, Technical Details, and Data Grounding — as tabs. Each tab renders the existing
 * overlay's body verbatim (via its `embedded` mode); this component owns the shared chrome (one modal,
 * one header, one close, Escape) and an accessible tablist. Documentation only.
 */
interface HubTab {
  id: string;
  label: string;
  sub: string;
  node: ReactNode;
}

const TABS: HubTab[] = [
  {
    id: "about",
    label: "About ChennAI",
    sub: "A quick tour of what ChennAI is and how it answers your counterparty credit risk questions.",
    node: <AboutChennAI embedded />,
  },
  {
    id: "architecture",
    label: "System Architecture",
    sub: "How ChennAI answers a question — hover any block for details. All data is fictional demo material.",
    node: <SystemArchitecture embedded />,
  },
  {
    id: "grounding",
    label: "Data Grounding",
    sub: "How ChennAI keeps every answer rooted in real system data — hover any block for the mechanism.",
    node: <DataGrounding embedded />,
  },
  {
    id: "tech",
    label: "Tech Stack",
    sub: "How ChennAI is built — hover any block for the tech behind it. All data is fictional demo material.",
    node: <TechnicalDetails embedded />,
  },
];

export function AboutHub({ onClose }: { onClose: () => void }) {
  const [activeId, setActiveId] = useState<string>(TABS[0].id);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const activeIndex = Math.max(0, TABS.findIndex((t) => t.id === activeId));
  const active = TABS[activeIndex];

  // Standard ARIA tabs keyboard model: arrow keys move focus + selection (automatic activation).
  const onTabKeyDown = (i: number) => (e: React.KeyboardEvent) => {
    let next = i;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") next = (i + 1) % TABS.length;
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = (i - 1 + TABS.length) % TABS.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = TABS.length - 1;
    else return;
    e.preventDefault();
    setActiveId(TABS[next].id);
    tabRefs.current[next]?.focus();
  };

  return (
    <div className="arch-overlay" role="dialog" aria-modal="true" aria-label="About ChennAI"
         onClick={onClose}>
      <div className="arch-modal hub-modal" onClick={(e) => e.stopPropagation()}>
        <header className="arch-head">
          <div>
            <h2 className="arch-title">About ChennAI</h2>
            <p className="arch-sub">{active.sub}</p>
          </div>
          <button className="arch-close" onClick={onClose} aria-label="Close about ChennAI">
            ×
          </button>
        </header>

        <div className="hub-tabs" role="tablist" aria-label="About ChennAI sections">
          {TABS.map((t, i) => (
            <button
              key={t.id}
              ref={(el) => { tabRefs.current[i] = el; }}
              role="tab"
              type="button"
              id={`hub-tab-${t.id}`}
              aria-selected={t.id === activeId}
              aria-controls={`hub-panel-${t.id}`}
              tabIndex={t.id === activeId ? 0 : -1}
              className={`hub-tab ${t.id === activeId ? "active" : ""}`.trim()}
              onClick={() => setActiveId(t.id)}
              onKeyDown={onTabKeyDown(i)}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div
          className="hub-panel"
          role="tabpanel"
          id={`hub-panel-${active.id}`}
          aria-labelledby={`hub-tab-${active.id}`}
          tabIndex={0}
        >
          {active.node}
        </div>
      </div>
    </div>
  );
}
