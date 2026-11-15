/** The brand mark and the top-bar actions: theme, About, Agent Canvas, Models, Sign out (T6.3). */
import { forwardRef, type RefObject } from "react";
import { ThemeToggle, type Theme } from "./ThemeToggle";

/** The forwarded ref is the Models button, so closing the pane can return focus to it (WS4). */
export const TopBar = forwardRef<
  HTMLButtonElement,
  {
    theme: Theme;
    paneOpen: boolean;
    onToggleTheme: () => void;
    onOpenAbout: () => void;
    onOpenCanvas: () => void;
    /** The Agent Canvas button, so closing the canvas can return focus to it. */
    canvasRef?: RefObject<HTMLButtonElement>;
    onToggleModels: () => void;
    onSignOut: () => void;
  }
>(function TopBar(
  { theme, paneOpen, onToggleTheme, onOpenAbout, onOpenCanvas, canvasRef, onToggleModels, onSignOut },
  ref,
) {
  return (
    <header className="topbar">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true">
          <i className="dot dot-amber" />
          <i className="dot dot-blue" />
          <i className="dot dot-purple" />
        </span>
        <span className="brand-name">ChennAI</span>
        <span className="brand-sub">Counterparty Credit Risk Assistant</span>
      </div>
      <div className="topbar-actions">
        <ThemeToggle theme={theme} onToggle={onToggleTheme} />
        <button className="topbar-btn" onClick={onOpenAbout} aria-haspopup="dialog">
          About ChennAI
        </button>
        <button ref={canvasRef} className="topbar-btn" onClick={onOpenCanvas} aria-haspopup="dialog">
          Agent Canvas
        </button>
        <button
          ref={ref}
          className="topbar-btn models-toggle"
          onClick={onToggleModels}
          aria-expanded={paneOpen}
          aria-haspopup="dialog"
        >
          Models
        </button>
        {/* Last in the group on purpose: keeps existing name-anchored selectors unambiguous and
            makes the tab-order change purely additive. */}
        <button className="topbar-btn" onClick={onSignOut}>
          Sign out
        </button>
      </div>
    </header>
  );
});
