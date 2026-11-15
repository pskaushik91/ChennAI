/** The chat shell: layout and wiring only (T6.3). State lives in the two hooks. */
import { useCallback, useEffect, useRef, useState } from "react";
import { fetchModelsInfo } from "./api";
import type { AgentModel, AgentModels, ModelsInfo } from "./types";
import { useChatStream } from "./hooks/useChatStream";
import { useConversations } from "./hooks/useConversations";
import { Composer } from "./components/Composer";
import { MessageList } from "./components/MessageList";
import { ModelPane } from "./components/ModelPane";
import { Sidebar } from "./components/Sidebar";
import { AboutHub } from "./components/AboutHub";
import { AgentCanvas } from "./components/canvas/AgentCanvas";
import { TopBar } from "./components/TopBar";
import type { Theme } from "./components/ThemeToggle";

// Theme state lives in Root, not here: the sign-in gate renders without App mounted, so the
// `data-theme` effect had to move above the gate to apply on the landing page too (P48).

export function App({
  theme,
  onToggleTheme,
  onSignOut,
}: {
  theme: Theme;
  onToggleTheme: () => void;
  onSignOut: () => void;
}) {
  const conv = useConversations();
  // Per-agent model selection (P29): session-only, sent per request, reset by New chat.
  const [agentModels, setAgentModels] = useState<AgentModels>({});
  const chat = useChatStream(conv, agentModels);
  const [input, setInput] = useState("");
  const [paneOpen, setPaneOpen] = useState(false);
  const [hubOpen, setHubOpen] = useState(false);
  const [canvasOpen, setCanvasOpen] = useState(false);
  // Which models this deployment runs (P59). Fetched once; the pane degrades to
  // "not configured" if the call fails, and nothing else depends on it.
  const [modelsInfo, setModelsInfo] = useState<ModelsInfo | null>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const modelsBtnRef = useRef<HTMLButtonElement>(null);
  const canvasBtnRef = useRef<HTMLButtonElement>(null);
  // Stable, because the canvas's focus trap re-runs (and re-focuses) when its onClose changes.
  const closeCanvas = useCallback(() => {
    setCanvasOpen(false);
    canvasBtnRef.current?.focus(); // return focus to the trigger (WS4)
  }, []);

  useEffect(() => {
    let live = true;
    fetchModelsInfo().then((info) => {
      if (live) setModelsInfo(info);
    });
    return () => {
      live = false;
    };
  }, []);

  // Focus the composer on first mount so keyboard users can type immediately.
  useEffect(() => {
    composerRef.current?.focus();
  }, []);

  function send(text: string) {
    if (!text.trim() || chat.busy) return;
    setInput("");
    void chat.submit(text);
  }

  // Start over: a fresh conversation_id, an empty composer, default models (P29), focus back on
  // the composer for keyboard users (WS4).
  function resetComposer() {
    setInput("");
    setAgentModels({});
    composerRef.current?.focus();
  }

  function newChat() {
    conv.create();
    resetComposer();
  }

  function deleteConversation(id: string) {
    // Refuse while a stream is in flight: the in-flight `updateActive` closure captures the
    // active id, so deleting that conversation mid-answer would silently discard the response.
    // The Sidebar also disables the control, but this is the load-bearing guard.
    if (chat.busy) return;
    if (conv.remove(id)) setAgentModels({}); // the last one went: a fresh session's models
  }

  function clearAllConversations() {
    // Same load-bearing guard as deleteConversation.
    if (chat.busy) return;
    conv.clearAll();
    resetComposer();
  }

  function setAgentModel(agent: string, model: AgentModel) {
    setAgentModels((m) => ({ ...m, [agent]: model }));
  }

  return (
    <div className="shell">
      <Sidebar
        conversations={conv.conversations}
        activeId={conv.active?.id ?? ""}
        onSelect={conv.select}
        onNew={newChat}
        onRename={conv.rename}
        onDelete={deleteConversation}
        onClearAll={clearAllConversations}
        busy={chat.busy}
      />
      <div className="app">
        <TopBar
          ref={modelsBtnRef}
          theme={theme}
          paneOpen={paneOpen}
          onToggleTheme={onToggleTheme}
          onOpenAbout={() => setHubOpen(true)}
          onOpenCanvas={() => setCanvasOpen(true)}
          canvasRef={canvasBtnRef}
          onToggleModels={() => setPaneOpen((o) => !o)}
          onSignOut={onSignOut}
        />
        <MessageList
          messages={conv.active?.messages ?? []}
          scrollKey={conv.conversations}
          answerArrived={chat.answerArrived}
          onSuggestion={send}
        />
        <Composer
          ref={composerRef}
          value={input}
          busy={chat.busy}
          onChange={setInput}
          onSubmit={() => send(input)}
          onStop={chat.stop}
        />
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
      {canvasOpen && <AgentCanvas onClose={closeCanvas} />}
    </div>
  );
}
