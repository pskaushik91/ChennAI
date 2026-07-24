# agents/jira/ — JIRA Agent

## Purpose & boundary
Specialist for project/issue tracking: status of tickets and epics, open issues/blockers/dependencies, sprint progress, assignments, and release readiness — in plain business language.

## Links
- Parent: [agents/](../CLAUDE.md) (shared runtime rules apply) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Tools: `work.get_issues` (+ `lineage.get_metadata`, retrieval API) — [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md)
- Result schema: [platform/contracts](../../platform/contracts/CLAUDE.md) · Data expectations: [docs/scenarios](../../docs/scenarios/CLAUDE.md) S6

## Governing source documents
- [List of subagents](<../../../ChennAI_list of subagents.md>) — Agent 3

## Domain rules (binding)
- Always call `work.get_issues` before answering any ticket query (runtime-enforced).
- Use standard JIRA terminology for statuses; **include ticket keys in every response** for traceability.
- Summarize descriptions in plain business language; blocker reasons come from the data, never inferred.

## Explicit refusals / non-goals
**Strictly read-only — never create, modify, or delete tickets.** No risk data or financial metrics (redirect to the risk agents). Release-note compilation belongs to [release-notes](../release-notes/CLAUDE.md). Out-of-domain → `REFUSED`.

## What must be built later (ordered)
1. System prompt per source doc + rules above.
2. Tool wiring on the shared runtime (filters: epic, sprint, status, blocked).
3. Integration tests: S6 epic status with child rollup, blocker query returns the seeded blocker + reason + key, assignee query, F1 limitation behaviour, write-request refusal.

## Interfaces
Input: task (+ ticket key/epic/sprint filters). Output: agent-result schema, provenance `source_system="work-management"`.

## Data / grounding / security / observability
No data ownership; correlation-ID logging; every claim cites ticket keys.

## Acceptance criteria
- Epic question returns seeded status, counts, blocker, next release — every item keyed and provenance-tagged.
- "Create a ticket for me" → refusal per [docs/governance](../../docs/governance/CLAUDE.md).

## Future test expectations
Deterministic integration tests; part of cross-domain scenario S9; evaluation coverage for unavailable work-management service.

## Assumptions & Phase 5+
Assumption: sprint semantics simplified (active/closed). Confluence-style documents/comments arrive via the work service in Phase 3. Phase 5+: worklog/edit-history summaries.

## Before changing this component
Filter/response changes sync with [services/work-management](../../services/work-management/CLAUDE.md) contract and release-notes agent expectations.

## Execution & verification
Run integration tests against the seeded stack; invoke the S6 epic + blocker questions and the write-refusal probe. Complete when acceptance criteria pass.
