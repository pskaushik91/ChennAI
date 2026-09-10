import { useEffect, useRef, useState } from "react";
import {
  deleteConversation as purgeConversationMemory,
  fetchModelsInfo,
  sendChatStream,
} from "./api";
import { applyProgress, progressLabel } from "./progress";
import type {
  AgentModel,
  AgentModels,
  ChatMessage,
  ChatTurn,
  Conversation,
  ModelsInfo,
  ProgressEventData,
} from "./types";
import { AssistantBubble } from "./components/AssistantBubble";
import { ModelPane } from "./components/ModelPane";
import { Sidebar } from "./components/Sidebar";
import { AboutHub } from "./components/AboutHub";
import { ThemeToggle, type Theme } from "./components/ThemeToggle";

const SUGGESTIONS = [
  "Hi — what can you help me with?",
  "Is our Goldman Sachs stress exposure within limits?",
  "Which counterparties do you have data on?",
];

// Conversations persist locally so they survive reloads (session-scoped, client-side only —
// the server keeps no chat history; per-conversation memory is keyed by conversation_id).
const STORAGE_KEY = "chennai.conversations.v2";

// Theme state lives in Root, not here: the sign-in gate renders without App mounted, so the
// `data-theme` effect had to move above the gate to apply on the landing page too (P48).

// Progress labelling lives in ./progress so it can be unit-tested (P45: several specialists
// can be in flight at once, so the label describes a set, not a single "current" agent).

function newConversation(): Conversation {
  return {
    id: crypto.randomUUID(),
    title: "New conversation",
    messages: [],
    createdAt: Date.now(),
  };
}

function loadConversations(): Conversation[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [newConversation()];
    const parsed = JSON.parse(raw) as Conversation[];
    const cleaned = parsed
      .filter((c) => c && typeof c.id === "string")
      .map((c) => ({
        ...c,
        messages: (c.messages ?? []).filter((m) => m.kind === "user" || m.kind === "assistant"),
      }));
    return cleaned.length > 0 ? cleaned : [newConversation()];
  } catch {
    return [newConversation()];
  }
}

export function App({
  theme,
  onToggleTheme,
  onSignOut,
}: {
  theme: Theme;
  onToggleTheme: () => void;
  onSignOut: () => void;
}) {
  // Load persisted conversations exactly once per mount so both initial states agree.
  const initialRef = useRef<Conversation[] | null>(null);
  if (initialRef.current === null) initialRef.current = loadConversations();
  const [conversations, setConversations] = useState<Conversation[]>(initialRef.current);
  const [activeId, setActiveId] = useState<string>(initialRef.current[0]?.id ?? "");
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [paneOpen, setPaneOpen] = useState(false);
  // Which models this deployment runs (P59). Fetched once; the pane degrades to
  // "not configured" if the call fails, and nothing else depends on it.
  const [modelsInfo, setModelsInfo] = useState<ModelsInfo | null>(null);
  useEffect(() => {
    let live = true;
    fetchModelsInfo().then((info) => {
      if (live) setModelsInfo(info);
    });
    return () => {
      live = false;
    };
  }, []);
  const [hubOpen, setHubOpen] = useState(false);
  // Per-agent model selection (P29): session-only, sent per request, reset by New chat.
  const [agentModels, setAgentModels] = useState<AgentModels>({});
  const listRef = useRef<HTMLDivElement>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const modelsBtnRef = useRef<HTMLButtonElement>(null);
  // When a fresh answer arrives, align its TOP into view (read from the start) instead of
  // jumping to the bottom of a long answer. Set just before the assistant message is inserted.
  const scrollToAnswerRef = useRef(false);
  // In-flight streaming request, so the Stop button can abort it.
  const abortRef = useRef<AbortController | null>(null);

  // Respect prefers-reduced-motion for auto-scroll and animations (WS4 accessibility).
  const reducedMotion =
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  // Focus the composer on first mount so keyboard users can type immediately.
  useEffect(() => {
    composerRef.current?.focus();
  }, []);

  const active = conversations.find((c) => c.id === activeId) ?? conversations[0];
  const messages = active?.messages ?? [];

  useEffect(() => {
    // Keep activeId valid if storage was reloaded.
    if (!conversations.some((c) => c.id === activeId) && conversations[0]) {
      setActiveId(conversations[0].id);
    }
  }, [conversations, activeId]);

  useEffect(() => {
    if (scrollToAnswerRef.current) {
      // A new assistant answer just rendered: bring its TOP into view so the user reads from
      // the beginning, rather than snapping to the bottom of a long answer.
      scrollToAnswerRef.current = false;
      const last = listRef.current?.lastElementChild as HTMLElement | null;
      last?.scrollIntoView({ block: "start", behavior: reducedMotion ? "auto" : "smooth" });
    } else {
      // Default (sending, streaming progress, conversation switch): follow the bottom so the
      // in-progress indicator stays visible.
      listRef.current?.scrollTo({
        top: listRef.current.scrollHeight,
        behavior: reducedMotion ? "auto" : "smooth",
      });
    }
    // Persist durable turns only (never transient pending/error placeholders).
    try {
      const durable = conversations.map((c) => ({
        ...c,
        messages: c.messages.filter((m) => m.kind === "user" || m.kind === "assistant"),
      }));
      localStorage.setItem(STORAGE_KEY, JSON.stringify(durable));
    } catch {
      /* storage unavailable — conversations still work in-memory */
    }
  }, [conversations]);

  function updateActive(fn: (msgs: ChatMessage[]) => ChatMessage[], title?: string) {
    setConversations((all) =>
      all.map((c) =>
        c.id === active.id
          ? { ...c, messages: fn(c.messages), title: title ?? c.title }
          : c,
      ),
    );
  }

  function buildHistory(): ChatTurn[] {
    const turns: ChatTurn[] = [];
    for (const m of messages) {
      if (m.kind === "user") turns.push({ role: "user", content: m.text });
      else if (m.kind === "assistant")
        turns.push({ role: "assistant", content: m.response.message_markdown });
    }
    return turns;
  }

  async function submit(text: string) {
    const trimmed = text.trim();
    if (!trimmed || busy || !active) return;
    const history = buildHistory();
    const autoTitle =
      active.title === "New conversation"
        ? trimmed.length > 34
          ? `${trimmed.slice(0, 34)}…`
          : trimmed
        : undefined;
    updateActive((m) => [...m, { kind: "user", text: trimmed }, { kind: "pending" }], autoTitle);
    setInput("");
    setBusy(true);
    const controller = new AbortController();
    abortRef.current = controller;
    const onProgress = (ev: ProgressEventData) => {
      updateActive((m) =>
        m.map((msg, i) =>
          // Fold into the previous pending state instead of replacing it, so specialists that
          // are still running stay visible when another one reports in (P45).
          i === m.length - 1 && msg.kind === "pending" ? applyProgress(msg, ev) : msg,
        ),
      );
    };
    try {
      const response = await sendChatStream(
        trimmed, history, active.id, agentModels, onProgress, controller.signal,
      );
      scrollToAnswerRef.current = true; // align the new answer's top into view
      updateActive((m) => [...m.slice(0, -1), { kind: "assistant", response }]);
    } catch (e) {
      if ((e as { name?: string })?.name === "AbortError") {
        // User pressed Stop — drop the pending placeholder, keep their message so they can resend.
        updateActive((m) => (m[m.length - 1]?.kind === "pending" ? m.slice(0, -1) : m));
      } else {
        const msg = e instanceof Error ? e.message : "The assistant is unreachable.";
        updateActive((m) => [...m.slice(0, -1), { kind: "error", text: msg }]);
      }
    } finally {
      abortRef.current = null;
      setBusy(false);
    }
  }

  function stop() {
    abortRef.current?.abort();
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit(input);
    }
  }

  function newChat() {
    const fresh = newConversation();
    setConversations((all) => [fresh, ...all]);
    setActiveId(fresh.id);
    setInput("");
    setAgentModels({}); // per-session model selection resets on New chat (P29)
    composerRef.current?.focus(); // return focus to the composer for keyboard users (WS4)
  }

  function renameConversation(id: string, title: string) {
    setConversations((all) => all.map((c) => (c.id === id ? { ...c, title } : c)));
  }

  function deleteConversation(id: string) {
    // Refuse while a stream is in flight: the in-flight `updateActive` closure captures
    // `active.id`, so deleting that conversation mid-answer would silently discard the response.
    // The Sidebar also disables the control, but this is the load-bearing guard.
    if (busy) return;

    // Purge the server-side memory graph for this conversation (P49). Deliberately not awaited —
    // the local delete must feel instant, and `purgeConversationMemory` cannot throw.
    void purgeConversationMemory(id);

    // Computed out here, then applied with plain setters. Never inside a setConversations updater:
    // StrictMode double-invokes updater functions, so any side effect there would fire twice.
    const next = conversations.filter((c) => c.id !== id);
    if (next.length === 0) {
      // Never leave the sidebar empty — deleting the last conversation starts a fresh one.
      const fresh = newConversation();
      setConversations([fresh]);
      setActiveId(fresh.id);
      setAgentModels({});
      return;
    }
    setConversations(next);
    // Only move the user if the conversation they were viewing is the one that went away.
    if (id === activeId) setActiveId(next[0].id);
  }

  function clearAllConversations() {
    // Same load-bearing guard as deleteConversation: an in-flight stream's `updateActive` closure
    // captures the active id, so clearing mid-answer would silently discard the response.
    if (busy) return;

    // One idempotent purge per conversation (P49). Deliberately not awaited and unable to throw,
    // exactly as the single delete does — the local clear must feel instant, and an unhandled
    // rejection would break the "zero console errors" assertion five Playwright specs enforce.
    // There is no bulk endpoint by design: the per-conversation DELETE already is the contract.
    conversations.forEach((c) => void purgeConversationMemory(c.id));

    // Computed and applied with plain setters, never inside a setConversations updater —
    // StrictMode double-invokes updaters, so a side effect there would fire twice.
    const fresh = newConversation();
    setConversations([fresh]); // never leave the sidebar empty
    setActiveId(fresh.id);
    setInput("");
    setAgentModels({}); // per-session model selection resets, as on New chat (P29)
    composerRef.current?.focus();
  }

  function setAgentModel(agent: string, model: AgentModel) {
    setAgentModels((m) => ({ ...m, [agent]: model }));
  }

  return (
    <div className="shell">
      <Sidebar
        conversations={conversations}
        activeId={active?.id ?? ""}
        onSelect={setActiveId}
        onNew={newChat}
        onRename={renameConversation}
        onDelete={deleteConversation}
        onClearAll={clearAllConversations}
        busy={busy}
      />
      <div className="app">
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
            <button
              className="topbar-btn"
              onClick={() => setHubOpen(true)}
              aria-haspopup="dialog"
            >
              About ChennAI
            </button>
            <button
              ref={modelsBtnRef}
              className="topbar-btn models-toggle"
              onClick={() => setPaneOpen((o) => !o)}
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
                  <button key={s} className="suggestion" onClick={() => submit(s)}>
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m, i) => {
            if (m.kind === "user") {
              return (
                <div key={i} className="bubble user">
                  <div className="bubble-role">You</div>
                  <div className="user-text">{m.text}</div>
                </div>
              );
            }
            if (m.kind === "pending") {
              return (
                <div key={i} className="bubble assistant pending">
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
                <div key={i} className="bubble assistant limited">
                  <div className="bubble-role">ChennAI</div>
                  <div className="markdown">⚠️ {m.text}</div>
                </div>
              );
            }
            return <AssistantBubble key={i} response={m.response} />;
          })}
        </main>

        <footer className="composer-wrap">
          <div className="composer">
            <textarea
              ref={composerRef}
              className="composer-input"
              placeholder="Ask about NSE utilization, stress exposure, limits…  (Enter to send)"
              value={input}
              rows={1}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={onKeyDown}
              disabled={busy}
              aria-label="Message ChennAI"
            />
            {busy && (
              <button className="stop" onClick={stop} aria-label="Stop generating">
                Stop
              </button>
            )}
            <button className="send" onClick={() => submit(input)} disabled={busy || !input.trim()}>
              {busy ? "…" : "Send"}
            </button>
          </div>
          <div className="disclaimer">
            Fictional demo — “Bank of Madras”, all counterparties, and all figures are invented. Not
            financial advice or a credit decision.
          </div>
        </footer>
      </div>
      {paneOpen && (
        <ModelPane
          models={agentModels}
          modelsInfo={modelsInfo}
          onChange={setAgentModel}
          onClose={() => {
            setPaneOpen(false);
            modelsBtnRef.current?.focus(); // return focus to the trigger (WS4)
          }}
        />
      )}
      {hubOpen && <AboutHub onClose={() => setHubOpen(false)} />}
    </div>
  );
}
