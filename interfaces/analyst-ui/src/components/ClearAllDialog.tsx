import { useRef } from "react";
import { createPortal } from "react-dom";
import { useFocusTrap } from "../hooks/useFocusTrap";

/**
 * Confirmation for "Clear all chats" — the one destructive action in the app that is global rather
 * than per-row.
 *
 * The sidebar's per-conversation delete deliberately uses an in-row two-step confirm (P49), and
 * `window.confirm` stays banned here as it is there. But this action needs a sentence of
 * explanation that will not fit in a 232px row, and it is not scoped to any one row, so it takes
 * the app's existing modal chrome (`.arch-overlay` / `.arch-modal`) and `useFocusTrap` — the same
 * pair behind the grounding audit and the model pane, so the three cannot drift apart.
 *
 * As in the row confirm, focus lands on Cancel and never on the destructive button, and Escape
 * (handled by the trap) cancels.
 */
export function ClearAllDialog({
  count,
  onCancel,
  onConfirm,
}: {
  count: number;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const modalRef = useRef<HTMLDivElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  useFocusTrap(modalRef, onCancel, cancelRef);

  // Portaled for the same reason as the grounding audit: a modal never renders inside the layout
  // it covers, so no ancestor's stacking context can trap it.
  return createPortal(
    <div
      className="arch-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Clear all chats"
      onClick={onCancel}
    >
      <div
        className="arch-modal confirm-modal"
        ref={modalRef}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="confirm-body">
          <h2 className="confirm-title">This will delete all chats.</h2>
          <p className="confirm-text">
            {count === 1
              ? "1 conversation and its server-side conversation memory"
              : `All ${count} conversations and their server-side conversation memory`}{" "}
            will be removed, and a new empty chat will be started. This cannot be undone.
          </p>
        </div>
        <div className="confirm-actions">
          {/* Cancel is focused, not the destructive button — same rule as the in-row confirm. */}
          <button className="confirm-cancel" onClick={onCancel} ref={cancelRef}>
            Cancel
          </button>
          <button className="confirm-danger" onClick={onConfirm}>
            Delete all chats
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
