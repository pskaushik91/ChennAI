# tests/contract/ — Contract Test Suite

## Purpose & boundary
Deterministic tests proving every public interface honours its schema: all REST endpoints of the six simulators, the Atlatica retrieval API, the public chat API, and **every MCP tool** (discovery + execution). No LLM involvement; fast enough to run on every schema change.

## Links
- Parent: [tests/](../CLAUDE.md) (harness, taxonomy) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Schemas under test: [platform/contracts](../../platform/contracts/CLAUDE.md) · Subjects: [services/*](../../services/CLAUDE.md), [knowledge/atlatica/retrieval](../../knowledge/atlatica/retrieval/CLAUDE.md), [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md), [interfaces/api](../../interfaces/api/CLAUDE.md)

## Governing source documents
- [Hallucination prevention doc](<../../../ChennAI_hallucination prevention and data grounding.md>) — schema validation as a grounding mechanism

## What must be built later (ordered)
1. Per-service suites (all six): response-model validation for every endpoint, envelope presence (`source_system`, `as_of_date`, `data_quality`, `correlation_id`), error-shape + code checks (`NOT_FOUND`, `VALIDATION_ERROR`), pagination behaviour, health/ready semantics, OpenAPI availability.
2. Retrieval suite: the three resolution outcomes (RESOLVED/AMBIGUOUS/NOT_FOUND), lineage response shape, provenance fields.
3. MCP tool suite: discovery returns compliant descriptions (positive uses + exclusions present), namespacing regex, scoped listing per agent matrix, per-tool I/O validation, error semantics (`UPSTREAM_UNAVAILABLE`, `MALFORMED_UPSTREAM`, scope errors).
4. Chat API suite: request validation, response contract validation, sanitized error mapping.
5. Wire into the "run on every public schema change" rule (root §7).

## Non-goals
No behaviour/figure assertions beyond schema conformance (integration's job), no LLM, no browser, no DB inspection.

## Interfaces
Consumes public HTTP/MCP interfaces via the shared harness only.

## Data / grounding / security
Runs against seeded services; asserts envelopes exist, not business values. Includes `assert_no_secrets` on all captured responses.

## Acceptance criteria
- 100% of public endpoints and 100% of registered MCP tools have at least one passing contract test (coverage checked against each service's OpenAPI and the gateway registry — no untested public surface).
- Suite is deterministic and runs in seconds.

## Future test expectations
This suite IS a test suite; its own health is verified by mutation-style spot checks during implementation (break a schema, watch it fail).

## Phase 3 — MCP stdio + new-surface contract tests
- Add `test_mcp_stdio.py`: MCP discovery lists all tools with compliant descriptions + namespacing; MCP `invoke` round-trips each tool with a valid envelope; scope-denied returns the MCP error; **HTTP↔stdio parity** per tool. Add contract tests for every WS4 new endpoint/field and the new chat/retrieval contract shapes (WS2/WS3/WS5). Deterministic; no LLM.
- **Acceptance:** 100% of registered tools tested over **both** transports; every new public endpoint has ≥1 passing contract test.

## Assumptions & Phase 5+
Assumption: pytest + httpx + the contract models as validators. Phase 5+: schema-drift detection against recorded OpenAPI snapshots.

## Before changing this component
Expectations change only when [platform/contracts](../../platform/contracts/CLAUDE.md) changes — never loosen a test to make an implementation pass without a decisions.md entry.

## Execution & verification
Run via `make test` with the stack seeded; verify the coverage check reports no untested endpoint/tool. Complete when green with full coverage.
