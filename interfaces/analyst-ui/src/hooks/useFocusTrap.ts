import { useEffect, type RefObject } from "react";

const FOCUSABLE = 'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])';

/**
 * Accessibility plumbing shared by modal dialogs (P34/WS4): move focus inside on open, keep Tab
 * within the dialog, and close on Escape. Focus returns to the trigger via the parent's onClose.
 *
 * Extracted from the former Models pane, and used by the grounding audit, the clear-all dialog and
 * the Agent Canvas with its confirm dialog — one copy, so they cannot drift apart. The
 * remaining overlays still hand-roll their own Escape handler and were left alone.
 *
 * The keydown listener is registered in the CAPTURE phase and stops propagation on Escape, so a
 * dialog opened from inside another surface closes only itself.
 */
export function useFocusTrap(
  containerRef: RefObject<HTMLElement | null>,
  onClose: () => void,
  initialFocusRef?: RefObject<HTMLElement | null>,
) {
  useEffect(() => {
    (initialFocusRef?.current ?? containerRef.current)?.focus();

    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.stopPropagation();
        onClose();
        return;
      }
      if (e.key !== "Tab" || !containerRef.current) return;
      const focusable = containerRef.current.querySelectorAll<HTMLElement>(FOCUSABLE);
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", onKey, true);
    return () => document.removeEventListener("keydown", onKey, true);
  }, [containerRef, onClose, initialFocusRef]);
}
