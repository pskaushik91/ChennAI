/** The conversation: the empty state with suggestions, then every message by kind (T6.3). */
import { useEffect, useRef, type MutableRefObject } from "react";
import { progressLabel } from "../progress";
import type { ChatMessage } from "../types";
import { AssistantBubble } from "./AssistantBubble";

const SUGGESTIONS = [
  "Hi — what can you help me with?",
  "Is our Goldman Sachs stress exposure within limits?",
  "Which counterparties do you have data on?",
];

function Message({ m }: { m: ChatMessage }) {
  if (m.kind === "user") {
    return (
      <div className="bubble user">
        <div className="bubble-role">You</div>
        <div className="user-text">{m.text}</div>
      </div>
    );
  }
  if (m.kind === "pending") {
    return (
      <div className="bubble assistant pending">
        <div className="bubble-role">ChennAI</div>
        <div className="typing">
          <span></span>
          <span></span>
          <span></span>
        </div>
        <div
          className="pending-note"
          data-stage={m.stage ?? "connecting"}
          data-agents={Object.keys(m.agents ?? {}).join(",")}
        >
          {progressLabel(m)}
        </div>
      </div>
    );
  }
  if (m.kind === "error") {
    return (
      <div className="bubble assistant limited">
        <div className="bubble-role">ChennAI</div>
        <div className="markdown">⚠️ {m.text}</div>
      </div>
    );
  }
  return <AssistantBubble response={m.response} />;
}

export function MessageList({
  messages,
  scrollKey,
  answerArrived,
  onSuggestion,
}: {
  messages: ChatMessage[];
  /** Scrolling re-runs whenever this changes identity — today, the whole conversations array. */
  scrollKey: unknown;
  /** Set by the chat stream just before an answer is inserted. */
  answerArrived: MutableRefObject<boolean>;
  onSuggestion: (text: string) => void;
}) {
  const listRef = useRef<HTMLElement>(null);

  useEffect(() => {
    // Respect prefers-reduced-motion for auto-scroll and animations (WS4 accessibility).
    const behavior =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches
        ? "auto"
        : "smooth";
    if (answerArrived.current) {
      // A new assistant answer just rendered: bring its TOP into view so the user reads from
      // the beginning, rather than snapping to the bottom of a long answer.
      answerArrived.current = false;
      const last = listRef.current?.lastElementChild as HTMLElement | null;
      last?.scrollIntoView({ block: "start", behavior });
    } else {
      // Default (sending, streaming progress): follow the bottom so the in-progress indicator
      // stays visible.
      listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior });
    }
  }, [scrollKey, answerArrived]);

  return (
    <main
      className="conversation"
      ref={listRef}
      aria-label="Conversation"
      aria-live="polite"
      aria-relevant="additions text"
    >
      {messages.length === 0 && (
        <div className="empty">
          <h1>Ask a counterparty credit risk question</h1>
          <p>
            Grounded answers with provenance from Bank of Madras source systems. All data is
            fictional demo material.
          </p>
          <div className="suggestions">
            {SUGGESTIONS.map((s) => (
              <button key={s} className="suggestion" onClick={() => onSuggestion(s)}>
                {s}
              </button>
            ))}
          </div>
        </div>
      )}
      {messages.map((m) => (
        <Message key={m.id} m={m} />
      ))}
    </main>
  );
}
