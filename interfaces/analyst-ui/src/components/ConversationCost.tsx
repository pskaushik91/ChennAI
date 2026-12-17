import { useId, useState } from "react";
import type { ChatMessage, ConversationCost as Cost } from "../types";

/** What the figure covers — fixed copy, approved with the feature (P86). */
export const COST_SCOPE =
  "Total API cost of this conversation: every model call, including the grounding evaluator, as billed by OpenRouter.";

const usd = (digits: number) =>
  new Intl.NumberFormat("en-US", {
    style: "currency", currency: "USD", minimumFractionDigits: digits, maximumFractionDigits: digits,
  });
const SMALL = usd(4);
const LARGE = usd(2);

/** Four decimals under $1 (a turn costs fractions of a cent), two from $1 up. */
export function formatUsd(value: number): string {
  return value < 0.99995 ? SMALL.format(value) : LARGE.format(value);
}

/** The conversation's running total as of its newest answer that carried one. The server keeps the
 *  total (P86), so the latest figure already includes every earlier turn, stopped ones too; an
 *  answer without a figure (memory unavailable) leaves the last known total in place. */
export function latestCost(messages: ChatMessage[]): Cost | null {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (m.kind === "assistant" && m.response.conversation_cost) return m.response.conversation_cost;
  }
  return null;
}

/**
 * The per-conversation API cost (P86): one small figure at the top-left of the conversation, with
 * what it covers and a breakdown by model on hover or keyboard focus. A conversation with no
 * recorded cost shows a dash rather than a $0 that would look like a measurement; a total missing
 * any call's price carries a "+" because the true figure may be higher.
 */
export function ConversationCost({ cost }: { cost: Cost | null }) {
  const [open, setOpen] = useState(false);
  const tipId = useId();
  const value = cost ? `${formatUsd(cost.total_usd)}${cost.complete ? "" : "+"}` : "—";
  return (
    <div className="conv-cost" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button
        type="button"
        className="conv-cost-btn"
        aria-describedby={open ? tipId : undefined}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => { if (e.key === "Escape") setOpen(false); }}
      >
        <span className="conv-cost-label">API cost</span> <span className="conv-cost-value">{value}</span>
      </button>
      {open && (
        <div id={tipId} role="tooltip" className="conv-cost-tip">
          <p>{COST_SCOPE}</p>
          {cost && !cost.complete && (
            <p className="conv-cost-note">
              Some calls' cost was not reported (for example, an answer stopped mid-way), so the
              true total may be higher.
            </p>
          )}
          {cost && cost.by_model.length > 0 ? (
            <ul aria-label="Cost by model">
              {cost.by_model.map((m) => (
                <li key={m.model}>
                  <span className="conv-cost-model">{m.model}</span>
                  <span className="conv-cost-amount">{formatUsd(m.usd)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="conv-cost-note">No cost recorded yet.</p>
          )}
        </div>
      )}
    </div>
  );
}
