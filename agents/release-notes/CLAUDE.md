# agents/release-notes/ — Release Notes Agent

## Purpose & boundary
Specialist that compiles release notes and change summaries from work-management data: what shipped in a sprint/release, bug fixes in a period, new features, known issues and workarounds, upcoming changes — in plain, non-technical business language with ticket references.

## Links
- Parent: [agents/](../CLAUDE.md) (shared runtime rules apply) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Tools: `work.get_issues`, `work.get_releases` (+ `lineage.get_metadata`, retrieval API) — [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md)
- Result schema: [platform/contracts](../../platform/contracts/CLAUDE.md) · Data expectations: [docs/scenarios](../../docs/scenarios/CLAUDE.md) S6

## Governing source documents
- [List of subagents](<../../../ChennAI_list of subagents.md>) — Agent 7

## Domain rules (binding)
- Always retrieve ticket/release data before compiling notes (runtime-enforced).
- **Categorize as Feature / Bug Fix / Enhancement / Known Issue** using seeded categories.
- Plain business language; **ticket references on every item** for traceability.
- **Include only changes present in the data** — never assumed or "probably shipped" items.

## Explicit refusals / non-goals
Read-only (no ticket creation/modification); no ticket-status Q&A beyond notes context (JIRA agent scope); no risk/financial data. Out-of-domain → `REFUSED`.

## What must be built later (ordered)
1. System prompt per source doc + rules above.
2. Tool wiring on the shared runtime; note-assembly logic grouping by category.
3. Integration tests: seeded release compiles into categorized notes with every item keyed; known issue appears under Known Issues; empty release → honest "nothing shipped" answer; unverified-change exclusion test (LLM double tempted with an extra item).

## Interfaces
Input: task (+ release_id/sprint/period). Output: agent-result schema, provenance `source_system="work-management"`.

## Data / grounding / security / observability
No data ownership; category taxonomy from seeds; correlation-ID logging.

## Acceptance criteria
- S6 release notes contain exactly the seeded linked issues, correctly categorized, each with its ticket key, provenance intact.
- No fabricated items under any test condition.

## Future test expectations
Deterministic integration tests; part of cross-domain S9; evaluation coverage for unavailable work-management service.

## Assumptions & Phase 5+
Assumption: release-note category is a seeded label on issues. Phase 5+: multi-release comparison, Confluence-style publishing (the work service adds documents/comments in Phase 3).

## Before changing this component
Category taxonomy changes sync with [services/work-management](../../services/work-management/CLAUDE.md) seeds and scenario docs.

## Execution & verification
Run integration tests against the seeded stack; invoke the release-notes question and the fabrication probe. Complete when acceptance criteria pass.
