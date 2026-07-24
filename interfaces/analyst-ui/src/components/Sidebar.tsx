import { useState } from "react";
import type { Conversation } from "../types";

/**
 * Multi-conversation sidebar (Phase 3): switch / rename / new, session-scoped. Each
 * conversation keeps its own history and server-side memory thread (conversation_id).
 */
export function Sidebar({
  conversations,
  activeId,
  onSelect,
  onNew,
  onRename,
  busy,
}: {
  conversations: Conversation[];
  activeId: string;
  onSelect: (id: string) => void;
  onNew: () => void;
  onRename: (id: string, title: string) => void;
  busy: boolean;
}) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");

  function commitRename(id: string) {
    const title = draft.trim();
    if (title) onRename(id, title);
    setEditingId(null);
  }

  return (
    <nav className="sidebar" aria-label="Conversations">
      <button className="newchat" onClick={onNew} disabled={busy}>
        + New chat
      </button>
      <ul className="conversation-list">
        {conversations.map((c) => (
          <li
            key={c.id}
            className={`conversation-item ${c.id === activeId ? "active" : ""}`}
            data-conversation-id={c.id}
          >
            {editingId === c.id ? (
              <input
                className="conversation-rename"
                value={draft}
                autoFocus
                aria-label="Conversation title"
                onChange={(e) => setDraft(e.target.value)}
                onBlur={() => commitRename(c.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") commitRename(c.id);
                  if (e.key === "Escape") setEditingId(null);
                }}
              />
            ) : (
              <>
                <button
                  className="conversation-select"
                  onClick={() => onSelect(c.id)}
                  disabled={busy}
                  title={c.title}
                >
                  {c.title}
                </button>
                <button
                  className="conversation-edit"
                  aria-label={`Rename ${c.title}`}
                  onClick={() => {
                    setEditingId(c.id);
                    setDraft(c.title);
                  }}
                >
                  ✎
                </button>
              </>
            )}
          </li>
        ))}
      </ul>
    </nav>
  );
}
