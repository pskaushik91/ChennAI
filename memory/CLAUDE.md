# memory/ — Per-Conversation Chat-Memory Knowledge Graph (libSQL)

## Purpose & boundary
A lightweight **libSQL knowledge graph** that makes chat conversations natural, intuitive, and
meaningful. It links each turn to the entities it mentions and to light facts about the user, then
serves a compact **memory context** the API injects into the agent. Scope is **per-conversation**
(keyed by `conversation_id`); a new chat uses a fresh id and starts empty. This is a pure
persistence component — it holds no business/domain data and calls no LLM.

## Links
- Parent: [Root specification](../CLAUDE.md) (component index §3; rules §5.9 permit SQLite/libSQL KGs)
- Orchestrated by: [interfaces/api](../interfaces/api/CLAUDE.md) (the only writer/reader; agents stay pure)
- Reference IDs for entity-linking come from [data/canonical](../data/canonical/CLAUDE.md) via the API's resolver.

## Design (nodes/edges + recursive CTE — mirrors the Atlatica KG pattern)
- **Backend:** embedded **libSQL** local file (`libsql-client`, `create_client_sync(url="file:…")`),
  path via `CHAT_MEMORY_DB` (default `memory/_data/chat_memory.db`, git-ignored). Verified to install
  and run on Python 3.14 (the native `libsql-experimental`/`libsql` bindings do **not** build on 3.14;
  `libsql-client` does — decision recorded in `docs/architecture/decisions.md`).
- **nodes**(id, conversation_id, kind ∈ {conversation, turn, entity, fact}, key, label, data JSON, seq)
  with `UNIQUE(conversation_id, kind, key)` for upserts.
- **edges**(id, conversation_id, src, dst, rel ∈ {has_turn, mentions, knows}).
- `context()` walks the graph from the conversation node with a **recursive CTE** (depth-bounded) to
  gather reachable entity/fact nodes, then formats a compact summary (user name, interests, and the
  most-recently mentioned counterparties — which helps resolve "it"/"that counterparty").

## Interfaces (Python, consumed by import)
`ConversationMemory`:
- `add_turn(conversation_id, role, content, entities=[{counterparty_id, display_name}], facts=[{key, value}])`
- `context(conversation_id) -> str` (empty string if nothing yet)
- `close()` — the sync client keeps a background thread alive; scripts/tests must close (the API
  process reuses one long-lived instance, so it closes on shutdown).

## Hybrid extraction (done by the API, passed in)
- **Deterministic entity-linking:** the API scans each user message against the canonical registry
  (resolver) and passes resolved counterparties in.
- **Light LLM fact pass:** the API extracts durable user facts (name, interests) as small JSON and
  passes them in. Both are best-effort; a memory failure never blocks or ungrounds an answer.

## Non-goals
No cross-conversation/user-level memory (per-conversation only); no domain/credit data (that lives
in services); no LLM calls inside this component; no auth; no cloud/remote libSQL (embedded only).
Fictional demo conversation data only — no secrets.

## Acceptance criteria
- Turns/entities/facts persist per conversation; `context()` recalls the user's name, interests, and
  recently discussed counterparties; different `conversation_id`s are fully isolated; "New chat"
  (new id) yields empty context.
- Memory errors are swallowed by the API (answers still return, grounded).

## Before changing this component
Schema/interface changes touch [interfaces/api](../interfaces/api/CLAUDE.md) (the only consumer) and
the root index. Keep it a pure store; extraction/linking stays in the orchestrating API.
