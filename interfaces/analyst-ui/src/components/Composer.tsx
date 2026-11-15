/** The message input, Send / Stop, and the fictional-demo disclaimer (T6.3). Enter sends. */
import { forwardRef } from "react";

export const Composer = forwardRef<
  HTMLTextAreaElement,
  {
    value: string;
    busy: boolean;
    onChange: (value: string) => void;
    onSubmit: () => void;
    onStop: () => void;
  }
>(function Composer({ value, busy, onChange, onSubmit, onStop }, ref) {
  function onKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      onSubmit();
    }
  }

  return (
    <footer className="composer-wrap">
      <div className="composer">
        <textarea
          ref={ref}
          className="composer-input"
          placeholder="Ask about NSE utilization, stress exposure, limits…  (Enter to send)"
          value={value}
          rows={1}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          disabled={busy}
          aria-label="Message ChennAI"
        />
        {busy && (
          <button className="stop" onClick={onStop} aria-label="Stop generating">
            Stop
          </button>
        )}
        <button className="send" onClick={onSubmit} disabled={busy || !value.trim()}>
          {busy ? "…" : "Send"}
        </button>
      </div>
      <div className="disclaimer">
        Fictional demo — “Bank of Madras”, all counterparties, and all figures are invented. Not
        financial advice or a credit decision.
      </div>
    </footer>
  );
});
