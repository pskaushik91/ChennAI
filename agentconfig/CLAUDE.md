# agentconfig/ — Saved Agent Configuration Store (libSQL)
> Component of **ChennAI** · map: [root CLAUDE.md](../CLAUDE.md) · records: [decisions](../docs/architecture/decisions.md) · [status](../docs/implementation-status.md)

## What it is
The store behind the Agent Canvas's saved edits (P81): each save appends an `AgentConfigDocument`
revision, and the current configuration is the highest one. Revision 0 (no row) means nothing was
saved, so every agent follows the code. A **pure store**, mirroring [memory/](../memory/CLAUDE.md):
no validation, no LLM, no business data.

## Design
- **Backend:** embedded libSQL via `libsql-client` (`create_client_sync(url="file:…")`). Path: an
  explicit `AgentConfigStore(db_path=…)` wins; otherwise `AGENT_CONFIG_DB`, else
  `[paths].agent_config_db` in `config/services.toml` (`agentconfig/_data/agent_config.db`,
  git-ignored).
- **`revisions`**(revision PK, created_at, action ∈ {save, reset, reset_all, revert},
  agents_changed JSON, document JSON). `save(document, expected_revision, action, agents_changed)`
  inserts revision max+1 **only while max still equals `expected_revision`** — one SQL statement,
  so two concurrent saves can never both land; otherwise `StaleRevision`.

## Binding rules
- **Stay a pure store.** It validates nothing: the API checks agents, sections, lengths and models
  against `agents.public.describe_agents` before saving (P81).
- **Append-only.** History is never rewritten; a reset or a revert is a new revision.
- **Imports nothing from `agents/` or `interfaces/`**; only the API imports it.
- **`close()` matters** — the sync client keeps a background thread.
- **Saved edits persist across runs**, so `tests/conftest.py` gives every test its own empty store,
  and live acceptance runs after `make agent-config-reset`.
- Holds prompt text users typed: never log a document, only agent names and the revision.

## Interfaces
`AgentConfigStore` — `current() -> (revision, AgentConfigDocument)` (raises on a corrupt row; the
API degrades to code defaults), `save(...) -> int`, `history(limit=50) -> list[RevisionInfo]`
(newest first; reads no document, so a corrupt one cannot hide the list), `get(revision) ->
(RevisionInfo, AgentConfigDocument) | None` (P82), `close()`. `python -m agentconfig reset`
(`make agent-config-reset`) appends a `reset_all` revision and works while the stack runs.

## Verification
`tests/integration/test_agent_config_store.py`: empty store, save, stale save writes nothing,
explicit path beats the env var, corrupt row raises, the reset CLI, history newest-first and capped
at 50, `get`, and history surviving a corrupt document.
