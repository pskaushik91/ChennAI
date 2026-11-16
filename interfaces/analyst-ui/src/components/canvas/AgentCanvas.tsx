import { useCallback, useRef, useState } from "react";

import { useAgentCanvas } from "../../hooks/useAgentCanvas";
import { useFocusTrap } from "../../hooks/useFocusTrap";
import type { AgentCanvasResponse, RevisionInfo } from "../../types";
import { AgentInspector, type Editing } from "./AgentInspector";
import { CanvasTree } from "./CanvasTree";
import { ConfirmDialog, type ConfirmRequest } from "./ConfirmDialog";
import type { AgentChange } from "./history";
import { HistoryPanel } from "./HistoryPanel";
import "./canvas.css";

const UNAVAILABLE = "Saved configuration is unavailable; agents are running on their defaults.";
const READ_ONLY = "Editing is switched off for this deployment.";

function labelOf(canvas: AgentCanvasResponse | null, agent: string): string {
  return canvas?.nodes.find((n) => n.name === agent)?.label ?? agent;
}

/**
 * Agent Canvas: the orchestrator, the six specialists and the grounding evaluator as a tree, with
 * an inspector that views every agent and edits what the agent allows — its model, its editable
 * prompt sections and added instructions — saved server-side for every user (P80, P81), and a
 * History view that lists the saved revisions and reverts to one (P82). Every save, reset, revert
 * and close-with-unsaved-edits goes through a confirm dialog. Pass a stable `onClose`.
 */
export function AgentCanvas({ onClose }: { onClose: () => void }) {
  const state = useAgentCanvas();
  const { canvas, status, error, reload, drafts, dirtyAgents, busy, notice } = state;
  const [selected, setSelected] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const modalRef = useRef<HTMLDivElement>(null);

  // The focus trap re-runs whenever its callback changes, so close reads the latest state through
  // a ref. While a confirm is open its own trap owns Escape; this one stands down.
  const latest = useRef({ dirty: dirtyAgents, confirmOpen: false, canvas });
  latest.current = { dirty: dirtyAgents, confirmOpen: confirm !== null, canvas };
  const cancelConfirm = useCallback(() => {
    setConfirm(null);
    modalRef.current?.focus();
  }, []);
  const requestClose = useCallback(() => {
    const { dirty, confirmOpen, canvas: c } = latest.current;
    if (confirmOpen) return;
    if (dirty.length === 0) return onClose();
    setConfirm({
      title: "Discard unsaved changes?",
      text: `Unsaved edits to ${dirty.map((a) => labelOf(c, a)).join(", ")} will be lost.`,
      confirmLabel: "Discard and close",
      onConfirm: () => {
        setConfirm(null);
        onClose();
      },
    });
  }, [onClose]);
  useFocusTrap(modalRef, requestClose);

  const confirmThen = (request: Omit<ConfirmRequest, "onConfirm">, run: () => Promise<boolean>) =>
    setConfirm({ ...request, onConfirm: () => { cancelConfirm(); void run(); } });

  const node = canvas?.nodes.find((n) => n.name === selected) ?? null;
  const label = node?.label ?? "";
  const editing: Editing = {
    selectable: canvas?.selectable_models ?? [],
    writable: Boolean(canvas?.writable && canvas.store_available),
    busy,
    draft: node ? drafts[node.name] : undefined,
    setDraft: (d) => node && state.setDraft(node.name, d),
    onDiscard: () => node && state.discard(node.name),
    onSave: () => node && confirmThen({
      title: `Save changes to ${label}?`,
      text: `This changes how ${label} answers for every user.`,
      confirmLabel: "Save for everyone",
    }, () => state.save(node.name)),
    onReset: () => node && confirmThen({
      title: `Reset ${label} to its defaults?`,
      text: `This changes how ${label} answers for every user: it follows the code defaults again.`,
      confirmLabel: "Reset for everyone",
    }, () => state.reset(node.name)),
  };
  const anyModified = canvas?.nodes.some((n) => n.modified) ?? false;
  const select = (agent: string) => {
    setSelected(agent);
    setShowHistory(false);
  };
  const onRevert = (info: RevisionInfo, changes: AgentChange[]) => {
    const unsaved = dirtyAgents.length
      ? ` Unsaved edits to ${dirtyAgents.map((a) => labelOf(canvas, a)).join(", ")} will be discarded.` : "";
    confirmThen({
      title: `Revert to revision ${info.revision}?`,
      text: `This changes how ${changes.map((c) => c.label).join(", ")} answer for every user. `
        + `It is saved as a new revision; the history is kept.${unsaved}`,
      confirmLabel: "Revert for everyone",
    }, () => state.revert(info.revision));
  };

  // The confirm is a sibling, not a child, of the overlay: React events bubble through portals,
  // so a click inside it would otherwise also reach the overlay's close handler.
  return (
    <>
    <div className="arch-overlay" onClick={requestClose}>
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
              How ChennAI's agents are configured — select one to see or edit its model and prompt.
              Saved changes apply to every user's next answer.
            </p>
          </div>
          <div className="canvas-head-actions">
            {status === "ready" && (
              <button type="button" className="canvas-secondary" aria-pressed={showHistory}
                      onClick={() => setShowHistory((v) => !v)}>
                History
              </button>
            )}
            {anyModified && editing.writable && (
              <button type="button" className="canvas-secondary" disabled={busy}
                      onClick={() => confirmThen({
                        title: "Reset every agent?",
                        text: "This removes every saved edit, for every user. The history is kept.",
                        confirmLabel: "Reset all for everyone",
                      }, state.resetAll)}>
                Reset all
              </button>
            )}
            <button className="arch-close" onClick={requestClose} aria-label="Close agent canvas">
              ×
            </button>
          </div>
        </header>
        {status === "loading" && <p className="canvas-state" role="status">Loading agents…</p>}
        {status === "error" && (
          <div className="canvas-state" role="alert">
            <p>{error ?? "The agent configuration is unavailable."}</p>
            <button type="button" className="topbar-btn" onClick={reload}>Retry</button>
          </div>
        )}
        {status === "ready" && canvas && (
          <>
            {(!canvas.store_available || !canvas.writable || notice) && (
              <div className="canvas-banners">
                {!canvas.store_available && <p className="canvas-banner" role="status">{UNAVAILABLE}</p>}
                {canvas.store_available && !canvas.writable && (
                  <p className="canvas-banner" role="status">{READ_ONLY}</p>
                )}
                {notice && <p className="canvas-banner" role="alert">{notice}</p>}
              </div>
            )}
            <div className="canvas-body">
              <CanvasTree nodes={canvas.nodes} selectable={canvas.selectable_models}
                          selected={showHistory ? null : selected} unsaved={dirtyAgents}
                          onSelect={select} />
              {showHistory ? (
                <HistoryPanel canvas={canvas} editable={editing.writable && !busy} onRevert={onRevert} />
              ) : (
                <AgentInspector node={node} editing={editing} />
              )}
            </div>
          </>
        )}
      </div>
    </div>
    {confirm && <ConfirmDialog request={confirm} onCancel={cancelConfirm} />}
    </>
  );
}
