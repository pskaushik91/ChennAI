# memory/ — Per-Conversation Chat-Memory Knowledge Graph (libSQL)
> Component of **ChennAI** · map: [root CLAUDE.md](../CLAUDE.md) · records: [decisions](../docs/architecture/decisions.md) · [status](../docs/implementation-status.md)

## What it is
A lightweight **libSQL knowledge graph** that makes conversations feel natural: it links each turn to
the entities it mentions and to light facts about the user, then serves a compact **memory context**
that the API injects into the agent call. A pure persistence component — no business data, no LLM
calls.

Scope is **per-conversation** (keyed by `conversation_id`); "New chat" uses a fresh id and starts
empty.

## Design
- **Backend:** embedded libSQL local file via `libsql-client`
  (`create_client_sync(url="file:…")`). Path: an explicit `ConversationMemory(db_path=…)` wins;
  otherwise `CHAT_MEMORY_DB`, else `[paths].chat_memory_db` in `config/services.toml`
  (`memory/_data/chat_memory.db`, git-ignored) — read at construction (P66, BUG-4). The native `libsql-experimental`/`libsql` bindings do
  **not** build on Python 3.14; `libsql-client` does.
- **`nodes`**(id, conversation_id, kind ∈ {conversation, turn, entity, fact}, key, label, data JSON,
  seq) with `UNIQUE(conversation_id, kind, key)` for upserts.
- **`edges`**(id, conversation_id, src, dst, rel ∈ {has_turn, mentions, knows}).
- **`costs`**(conversation_id, model, usd, calls, unreported), PK `(conversation_id, model)`: the
  running API cost per conversation (P86). A table of its own, never a graph node — accounting is not
  context — updated by atomic `usd = usd + excluded.usd` increments.
- `context()` walks from the conversation node with a depth-bounded **recursive CTE**, gathers the
  reachable entity/fact nodes, and formats a compact summary — the user's name, interests, and the
  most-recently mentioned counterparties, which is what lets "it"/"that counterparty" resolve. Each
  counterparty is listed as `display name [canonical ID]` (P79): the ID is what a tool takes, and
  with the name alone a model on a follow-up turn invented one.

## Binding rules
- **Stay a pure store.** Extraction and entity-linking are the API's job (deterministic linking
  against the canonical registry, plus a light LLM fact pass) and are passed in. No LLM call belongs
  here.
- **Per-conversation only** — no cross-conversation or user-level memory, no auth, no remote libSQL.
- **A memory failure must never block or unground an answer.** The API swallows errors; the turn still
  returns, still grounded.
- **Deletes are per-conversation and idempotent.** `delete_conversation` is scoped by
  `conversation_id`, removes edges before nodes (there are no foreign keys, so this ordering means an
  interrupted delete can never leave edges pointing at removed nodes), leaves every other
  conversation untouched, and returns 0 for an unknown id rather than raising.
- **`close()` matters.** The sync client keeps a background thread alive; scripts and tests must
  close. The API process reuses one long-lived instance and closes it on shutdown.
- Fictional demo conversation data only; no secrets, no domain/credit data.

## Interfaces
`ConversationMemory`, consumed by import — and **only** by [interfaces/api](../interfaces/CLAUDE.md):
- `add_turn(conversation_id, role, content, entities=[{counterparty_id, display_name}], facts=[{key, value}])`
- `context(conversation_id) -> str` (empty string when there is nothing yet)
- `delete_conversation(conversation_id) -> int` — purges every node, edge and cost row for that id,
  returning how many nodes were removed (P49)
- `add_costs(conversation_id, {model: ModelTally})` and `costs(conversation_id) -> {model: ModelTally}`
  — the per-conversation API cost (P86); `ModelTally` is `chennai_platform.shared.usage`'s
- `close()`

## Verification
Turns, entities, and facts persist per conversation; `context()` recalls the user's name, interests,
and recently discussed counterparties; different `conversation_id`s are fully isolated; a new id
yields empty context; `delete_conversation` empties that id's context, leaves a sibling conversation
intact, returns 0 for an unknown id, and is safe to repeat; and an induced memory error still returns
a grounded answer. These live in `tests/integration/test_chat_memory.py` (P49).

**Before changing:** schema or interface changes touch only [interfaces/api](../interfaces/CLAUDE.md)
— keep it that way.
