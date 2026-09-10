import { useRef, useState } from "react";
import { ClearAllDialog } from "./ClearAllDialog";
import type { Conversation } from "../types";

/**
 * Multi-conversation sidebar (Phase 3): switch / rename / new / delete, session-scoped. Each
 * conversation keeps its own history and server-side memory thread (conversation_id).
 *
 * Delete uses a two-step confirm inside the row (P49) rather than `window.confirm`: a native
 * dialog looks unpolished, sits awkwardly with the axe and Playwright suites, and cannot be
 * styled. Focus goes to Cancel, never to the destructive button.
 *
 * "Clear all chats" is the one exception to the in-row pattern — it is not scoped to a row, and its
 * warning does not fit in one — so it confirms in a modal instead (`ClearAllDialog`). The
 * `window.confirm` ban and the focus rule apply there unchanged. Focus ownership is split so the
 * two handlers cannot race: on cancel/Escape the sidebar restores its own button; on confirm the
 * parent owns focus and sends it to the composer, exactly as "New chat" does.
 */
export function Sidebar({
  conversations,
  activeId,
  onSelect,
  onNew,
  onRename,
  onDelete,
  onClearAll,
  busy,
}: {
  conversations: Conversation[];
  activeId: string;
  onSelect: (id: string) => void;
  onNew: () => void;
  onRename: (id: string, title: string) => void;
  onDelete: (id: string) => void;
  onClearAll: () => void;
  busy: boolean;
}) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  // Independent of editingId, but mutually exclusive: opening one closes the other, so a row is
  // never simultaneously being renamed and confirmed.
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [clearingAll, setClearingAll] = useState(false);
  const clearAllRef = useRef<HTMLButtonElement>(null);

  function commitRename(id: string) {
    const title = draft.trim();
    if (title) onRename(id, title);
    setEditingId(null);
  }

  function startRename(c: Conversation) {
    setConfirmingId(null);
    setEditingId(c.id);
    setDraft(c.title);
  }

  function startConfirm(id: string) {
    setEditingId(null);
    setConfirmingId(id);
  }

  function startClearAll() {
    // Only one destructive/edit affordance is open at a time, whatever its scope.
    setEditingId(null);
    setConfirmingId(null);
    setClearingAll(true);
  }

  function cancelClearAll() {
    setClearingAll(false);
    // The dialog unmounts the focused Cancel button; without this focus falls to <body>.
    clearAllRef.current?.focus();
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
            ) : confirmingId === c.id ? (
              <div
                className="conversation-confirm-row"
                role="group"
                aria-label={`Delete ${c.title}?`}
                onKeyDown={(e) => {
                  if (e.key === "Escape") setConfirmingId(null);
                }}
              >
                <span className="conversation-confirm-text">Delete?</span>
                {/* Cancel is focused, not Confirm: a destructive action is never the default, and
                    moving focus here is itself the announcement to a screen reader. */}
                <button
                  className="conversation-cancel"
                  autoFocus
                  aria-label={`Cancel deleting ${c.title}`}
                  onClick={() => setConfirmingId(null)}
                >
                  No
                </button>
                <button
                  className="conversation-confirm"
                  aria-label={`Confirm delete ${c.title}`}
                  onClick={() => {
                    setConfirmingId(null);
                    onDelete(c.id);
                  }}
                >
                  Yes
                </button>
              </div>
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
                  onClick={() => startRename(c)}
                >
                  ✎
                </button>
                <button
                  className="conversation-delete"
                  aria-label={`Delete ${c.title}`}
                  title={`Delete ${c.title}`}
                  disabled={busy}
                  onClick={() => startConfirm(c.id)}
                >
                  ×
                </button>
              </>
            )}
          </li>
        ))}
      </ul>
      <button
        className="clear-all"
        onClick={startClearAll}
        disabled={busy}
        aria-haspopup="dialog"
        ref={clearAllRef}
      >
        Clear all chats
      </button>
      {clearingAll && (
        <ClearAllDialog
          count={conversations.length}
          onCancel={cancelClearAll}
          onConfirm={() => {
            // Deliberately does NOT restore focus here: the parent starts a fresh conversation and
            // moves focus to the composer, and two owners would race on render order.
            setClearingAll(false);
            onClearAll();
          }}
        />
      )}
    </nav>
  );
}
