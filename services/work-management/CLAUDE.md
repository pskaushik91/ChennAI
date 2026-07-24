# services/work-management/ — JIRA/Confluence-Style Work Tracking Simulator

## Purpose & boundary
Simulates a **JIRA/Confluence-like read-only API** (the production "via Quill" integration is out of scope per decision D5): epics, issues, sprints, releases, blockers, and release-note-relevant metadata. Port **8106**, SQLite-backed, read-only, LLM/MCP-unaware.

## Links
- Parent: [services/](../CLAUDE.md) (shared conventions) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Contracts: [platform/contracts](../../platform/contracts/CLAUDE.md) · Seeds: [data/seeds](../../data/seeds/CLAUDE.md) · IDs: [data/canonical](../../data/canonical/CLAUDE.md) (ticket-key + release-ID formats)
- Consumed by: [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md) (`work.*` tools) for the JIRA and Release Notes agents.

## Governing source documents
- [Underlying systems doc](<../../../ChennAI_List of underlying systems exposing REST APIs.md>) — System 6

## What must be built later (ordered)
1. SQLite schema: issues (key, type EPIC/STORY/BUG/TASK, summary, description, status, assignee, sprint, epic link, labels incl. release-note category Feature/Bug Fix/Enhancement/Known Issue, blocker flag + reason), sprints (id, name, dates, state), releases (id, version, date, status, linked issue keys).
2. Seed loader (50–80 tickets across 2–3 epics and 4–6 sprints, 2–3 releases, ≥1 known issue, ≥1 blocker with explicit reason, fictional assignee names — S6 characteristics per the seeds scale spec).
3. Endpoints:
   - `GET /api/v1/issues?sprint|epic_key|status|blocked&…` → paginated, filterable.
   - `GET /api/v1/issues/{ticket_key}`
   - `GET /api/v1/epics/{ticket_key}` → epic + child rollup counts.
   - `GET /api/v1/sprints?state`, `GET /api/v1/releases`, `GET /api/v1/releases/{release_id}` → linked issues for release notes.
4. OpenAPI, health/ready, contract tests, smoke script.

## Non-goals
**No create/update/delete of tickets** (read-only is a safety boundary), no risk/financial data, no auth. Phase 1–2: no Confluence content; **Phase 3 adds** a read-only documents + comments surface.

## Interfaces
Endpoints above + OpenAPI. Ticket keys use the canonical format (e.g. `CHEN-###`) and must appear in all responses for traceability.

## Data ownership & storage
Owns `work_management.sqlite`. IDs: `ticket_key`, `release_id`, sprint IDs. `source_system="work-management"` (display: "JIRA/Confluence").

## Grounding / provenance / observability
Envelope mandatory (as-of semantics: record last-updated timestamps); correlation-ID logging; blockers must carry explicit reasons so agents never infer them.

## Acceptance criteria
- Epic query returns the manifest's rollup counts; blocked-issues filter returns the manifest's blocker(s) with reasons; release query returns categorized linked issues sufficient to compile S6 release notes.
- Contract tests + smoke pass.

## Future test expectations
Contract tests, smoke script, JIRA + Release Notes agent integration tests. Deterministic; no LLM.

## Phase 3 — Confluence-style documents + comments
- **Build:** add a Confluence-like documents table (pages with body, author, linked issues) and comments on issues/pages, exposed read-only via new endpoints + gateway tool(s). Ticket keys/links stay canonical.
- **Tests:** contract tests for the documents/comments endpoints (envelope + schema + pagination); linked-issue references resolve to real tickets; blocker/known-issue behaviour unchanged.
- **Acceptance:** documents + comments retrievable via HTTP with valid envelopes and canonical links; S6 epic/blocker/release behaviour unchanged; manifest records ≥1 document + ≥1 comment.

## Assumptions & Phase 5+
Assumption: read-only documents/comments suffice. Phase 5+: worklogs, edit history, rich Confluence rendering.

## Before changing this component
Contracts first; then gateway `work.*` wrappers, [agents/jira](../../agents/jira/CLAUDE.md) and [agents/release-notes](../../agents/release-notes/CLAUDE.md) expectations, docs/contracts, tests.

## Execution & verification
Start on 8106, health/ready, curl epic/blockers/release queries and assert S6 manifest facts, run contract tests. Complete when all pass via HTTP only.
