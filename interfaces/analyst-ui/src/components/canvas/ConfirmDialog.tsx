import { useRef } from "react";
import { createPortal } from "react-dom";

import { useFocusTrap } from "../../hooks/useFocusTrap";

export interface ConfirmRequest {
  title: string;
  text: string;
  confirmLabel: string;
  onConfirm: () => void;
}

/**
 * The Agent Canvas's confirmation (P81): save, reset, reset all, and closing with unsaved edits.
 * The chrome of `ClearAllDialog` — portaled, `useFocusTrap`, focus lands on Cancel, Escape
 * cancels, never `window.confirm` — but with a blue primary button: saving a configuration is a
 * deliberate change, not a deletion, and red is reserved for breaches.
 */
export function ConfirmDialog({ request, onCancel }: { request: ConfirmRequest; onCancel: () => void }) {
  const modalRef = useRef<HTMLDivElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  useFocusTrap(modalRef, onCancel, cancelRef);

  return createPortal(
    <div className="arch-overlay canvas-confirm-overlay" onClick={onCancel}>
      <div
        className="arch-modal confirm-modal"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="canvas-confirm-title"
        aria-describedby="canvas-confirm-text"
        ref={modalRef}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="confirm-body">
          <h2 className="confirm-title" id="canvas-confirm-title">{request.title}</h2>
          <p className="confirm-text" id="canvas-confirm-text">{request.text}</p>
        </div>
        <div className="confirm-actions">
          <button type="button" className="confirm-cancel" onClick={onCancel} ref={cancelRef}>
            Cancel
          </button>
          <button type="button" className="canvas-primary" onClick={request.onConfirm}>
            {request.confirmLabel}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
