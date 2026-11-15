/**
 * One chat turn in flight: submit, stream progress into the pending bubble, stop (T6.3; P28, P45).
 */
import { useRef, useState } from "react";
import { sendChatStream } from "../api";
import { applyProgress } from "../progress";
import type { AgentModels, ChatMessage, ChatTurn, ProgressEventData } from "../types";
import { DEFAULT_TITLE, type ConversationsState } from "./useConversations";

const AUTO_TITLE_CHARS = 34;

function historyOf(messages: ChatMessage[]): ChatTurn[] {
  const turns: ChatTurn[] = [];
  for (const m of messages) {
    if (m.kind === "user") turns.push({ role: "user", content: m.text });
    else if (m.kind === "assistant")
      turns.push({ role: "assistant", content: m.response.message_markdown });
  }
  return turns;
}

function autoTitle(title: string, text: string): string | undefined {
  if (title !== DEFAULT_TITLE) return undefined;
  return text.length > AUTO_TITLE_CHARS ? `${text.slice(0, AUTO_TITLE_CHARS)}…` : text;
}

const newId = () => crypto.randomUUID();

export function useChatStream(conv: ConversationsState, agentModels: AgentModels) {
  const [busy, setBusy] = useState(false);
  // In-flight streaming request, so the Stop button can abort it.
  const abortRef = useRef<AbortController | null>(null);
  // Set just before an answer is inserted, so the message list aligns the answer's TOP into view.
  const answerArrived = useRef(false);

  async function submit(text: string) {
    const trimmed = text.trim();
    const { active, updateActive } = conv; // this render's: an answer lands where it was asked
    if (!trimmed || busy || !active) return;
    const history = historyOf(active.messages);
    // Ids are minted out here, never inside an updater: StrictMode double-invokes updaters, so a
    // UUID minted there would differ between the two runs.
    const question: ChatMessage = { id: newId(), kind: "user", text: trimmed };
    const placeholder: ChatMessage = { id: newId(), kind: "pending" };
    updateActive((m) => [...m, question, placeholder], autoTitle(active.title, trimmed));
    setBusy(true);
    const controller = new AbortController();
    abortRef.current = controller;
    const onProgress = (ev: ProgressEventData) => {
      updateActive((m) =>
        m.map((msg, i) =>
          // Fold into the previous pending state instead of replacing it, so specialists that
          // are still running stay visible when another one reports in (P45).
          i === m.length - 1 && msg.kind === "pending" ? { ...applyProgress(msg, ev), id: msg.id } : msg,
        ),
      );
    };
    try {
      const response = await sendChatStream(
        trimmed, history, active.id, agentModels, onProgress, controller.signal,
      );
      const answer: ChatMessage = { id: newId(), kind: "assistant", response };
      answerArrived.current = true;
      updateActive((m) => [...m.slice(0, -1), answer]);
    } catch (e) {
      if ((e as { name?: string })?.name === "AbortError") {
        // User pressed Stop — drop the pending placeholder, keep their message so they can resend.
        updateActive((m) => (m[m.length - 1]?.kind === "pending" ? m.slice(0, -1) : m));
      } else {
        const text = e instanceof Error ? e.message : "The assistant is unreachable.";
        const failure: ChatMessage = { id: newId(), kind: "error", text };
        updateActive((m) => [...m.slice(0, -1), failure]);
      }
    } finally {
      abortRef.current = null;
      setBusy(false);
    }
  }

  function stop() {
    abortRef.current?.abort();
  }

  return { busy, submit, stop, answerArrived };
}
