/**
 * The sidebar's conversations: state, local persistence, and create / rename / delete / clear
 * (T6.3). Session-scoped and client-side only — the server keeps no chat history; its
 * per-conversation memory is keyed by `conversation_id` and purged through `api.ts` (P49).
 */
import { useEffect, useRef, useState } from "react";
import { deleteConversation as purgeConversationMemory } from "../api";
import { KEYS, readJSON, write } from "../storage";
import type { ChatMessage, Conversation } from "../types";

/** The title of a conversation nobody has written in yet — also the auto-title sentinel. */
export const DEFAULT_TITLE = "New conversation";

export function newConversation(): Conversation {
  return { id: crypto.randomUUID(), title: DEFAULT_TITLE, messages: [], createdAt: Date.now() };
}

const isDurable = (m: ChatMessage) => m.kind === "user" || m.kind === "assistant";

/** Stored conversations, durable turns only; messages stored before ids existed get one. */
function loadConversations(): Conversation[] {
  const parsed = readJSON<Conversation[] | null>(localStorage, KEYS.conversations, null);
  if (!Array.isArray(parsed)) return [newConversation()];
  const cleaned = parsed
    .filter((c) => c && typeof c.id === "string")
    .map((c) => ({
      ...c,
      messages: (c.messages ?? [])
        .filter(isDurable)
        .map((m) => (typeof m.id === "string" ? m : { ...m, id: crypto.randomUUID() })),
    }));
  return cleaned.length > 0 ? cleaned : [newConversation()];
}

export function useConversations() {
  // Load persisted conversations exactly once per mount so both initial states agree. A lazy
  // useState initializer is not enough: StrictMode runs it twice and each run mints a UUID.
  const initialRef = useRef<Conversation[] | null>(null);
  if (initialRef.current === null) initialRef.current = loadConversations();
  const [conversations, setConversations] = useState<Conversation[]>(initialRef.current);
  const [activeId, setActiveId] = useState<string>(initialRef.current[0]?.id ?? "");

  const active = conversations.find((c) => c.id === activeId) ?? conversations[0];

  useEffect(() => {
    // Keep activeId valid if storage was reloaded.
    if (!conversations.some((c) => c.id === activeId) && conversations[0]) {
      setActiveId(conversations[0].id);
    }
  }, [conversations, activeId]);

  useEffect(() => {
    // Persist durable turns only (never transient pending/error placeholders).
    const durable = conversations.map((c) => ({ ...c, messages: c.messages.filter(isDurable) }));
    write(localStorage, KEYS.conversations, JSON.stringify(durable));
  }, [conversations]);

  /** Apply `fn` to the active conversation's messages. A caller that holds this function across
   * an await keeps writing to the conversation that was active when it was obtained. */
  function updateActive(fn: (msgs: ChatMessage[]) => ChatMessage[], title?: string) {
    setConversations((all) =>
      all.map((c) =>
        c.id === active.id ? { ...c, messages: fn(c.messages), title: title ?? c.title } : c,
      ),
    );
  }

  function create(): Conversation {
    const fresh = newConversation();
    setConversations((all) => [fresh, ...all]);
    setActiveId(fresh.id);
    return fresh;
  }

  function rename(id: string, title: string) {
    setConversations((all) => all.map((c) => (c.id === id ? { ...c, title } : c)));
  }

  /** Delete one conversation. Returns true when it was the last one and a fresh one replaced it. */
  function remove(id: string): boolean {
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
      return true;
    }
    setConversations(next);
    // Only move the user if the conversation they were viewing is the one that went away.
    if (id === activeId) setActiveId(next[0].id);
    return false;
  }

  function clearAll() {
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
  }

  return { conversations, active, select: setActiveId, create, rename, remove, clearAll,
           updateActive };
}

export type ConversationsState = ReturnType<typeof useConversations>;
