# platform/contracts/ — Canonical Schemas & Contracts (Single Source of Truth)

## Purpose & boundary
The machine-authoritative definitions of every shared data shape in the POC. If a shape crosses a component boundary, it is defined **here and only here**: response envelopes, error shapes, REST conventions, MCP tool I/O schemas, agent-result schema, knowledge-retrieval schemas, and the chat API contract. Contracts come first (Phase-1 step 1, root §4) — a shape's consumers may not be built before the shape exists. In Phase 1 only the slice's contracts are needed; breadth lands in Phase 2.

## Links
- Parent: [platform/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Sibling: [shared/](../shared/CLAUDE.md) (uses these types) · Canonical IDs: [data/canonical](../../data/canonical/CLAUDE.md)
- Documented (human-readable) in [docs/contracts](../../docs/contracts/CLAUDE.md).
- Consumers: every service, the gateway, all agents, retrieval, the public API, and all test suites.

## Governing source documents
- [Hallucination prevention doc](<../../../ChennAI_hallucination prevention and data grounding.md>) — mandatory `source_system`, `as_of_date`, schema-validated responses, structured JSON-RPC errors
- [Underlying systems doc](<../../../ChennAI_List of underlying systems exposing REST APIs.md>) — per-system fields

## What must be built later (ordered)
1. **Common envelope**: every data-bearing response includes `source_system: str`, `as_of_date: ISO date`, `data_quality: COMPLETE|PARTIAL|STALE`, `correlation_id: str`. Money fields are numeric USD (no strings like "2.09B").
2. **Error shape** (all REST + MCP): `{"error": {"code": str, "message": str, "correlation_id": str, "details": object|null}}` — deterministic codes (e.g. `NOT_FOUND`, `VALIDATION_ERROR`, `UPSTREAM_UNAVAILABLE`, `STALE_DATA`, `AMBIGUOUS_ENTITY`).
3. **REST conventions**: base path `/api/v1`, `GET /health` (liveness) and `GET /ready` (readiness incl. DB check), pagination (`limit`/`offset` + `total`), filtering by canonical IDs and dates.
4. **Per-service response models** for all six simulators (fields per each service's CLAUDE.md).
5. **MCP tool I/O models** for the namespaced tools in [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md) — typed inputs, typed outputs embedding the common envelope, error semantics.
6. **Agent-result schema**: `{agent, status: OK|PARTIAL|FAILED|REFUSED, claims: [{text, value?, source_system, tool, as_of_date, data_quality}], warnings: [], limitations: [], correlation_id}` — per-claim provenance is mandatory.
7. **Knowledge-retrieval schemas**: concept lookup, entity resolution (resolved / ambiguous-with-candidates / not-found), lineage traversal results.
8. **Chat API contract** ([interfaces/api](../../interfaces/api/CLAUDE.md)): request `{message, conversation_id?, history?}`; response `{message_markdown, provenance: [...], source_systems, tools_used, as_of_date, data_quality, correlation_id, warnings, limitations, error_state?, events?}` with optional streaming/progress events.
9. **Seed expectations-manifest schema** ([data/seeds](../../data/seeds/CLAUDE.md) / [docs/scenarios](../../docs/scenarios/CLAUDE.md)): per scenario ID → selected canonical IDs, dates/periods, computed expected values, and invariants — the machine contract between seed generation and all test suites.

## Non-goals
No business logic, no HTTP servers, no data, no per-component private models (those stay in their components), no OpenAPI authorship for services (each service owns its OpenAPI, generated from these models).

## Interfaces
Owns all cross-boundary Pydantic models + exported JSON Schemas. Consumed by import everywhere.

## Data / grounding / security
Defines (does not store) canonical field names for IDs from [data/canonical](../../data/canonical/CLAUDE.md) (`counterparty_id`, `legal_entity_id`, `portfolio_id`, `business_line_id`, `product_id`, `scenario_id`, `report_date`, `ticket_key`, `release_id`, `source_system_id`). Validation is the grounding mechanism: any response failing validation must be treated as malformed upstream data, surfaced as a limitation — never silently coerced.

## Acceptance criteria
- Every cross-boundary payload in the running system validates against a model defined here (contract tests prove it).
- No duplicate schema definitions exist elsewhere (grep check at final acceptance).
- Envelope and error shape identical across all six services, gateway, retrieval, and public API.

## Future test expectations
Unit tests for model validation edge cases; the entire [tests/contract](../../tests/contract/CLAUDE.md) suite is effectively this component's acceptance test. Deterministic; no LLM needed.

## Phase 3 — new contract shapes (contracts-first, decisions P26/P28/P29)
- **Build (add, don't break):** `ChatRequest.agent_models: dict[str,str]` (P29); an SSE **progress-event** model (`classifying|resolving_entities|agent_running|synthesizing|final`) (P28); retrieval **semantic-score + AI-variance** fields (P26); and the WS4 per-service response-model additions (PFE/MtM, shock params, temp/pending limits + audit, desk-level RWA + query surface, documents/comments). All additive/optional so existing consumers keep validating.
- **Tests:** every new model has a contract test; existing envelopes/responses validate unchanged; the allowlist for `agent_models` is enforced at the API (not in the model) so the contract stays transport-neutral.
- **Acceptance:** new shapes validate; no existing contract test regresses; contracts remain the single source of truth (grep: no duplicated schemas).

## Assumptions & Phase 5+
Assumptions: Pydantic v2; single shared version for all contracts (no per-contract versioning yet). Phase 4 (P34): FX/currency additive money fields + FX-rate shapes (WS1) and the new tool input schemas (WS3). Phase 5+: semantic versioning per contract family; compatibility aliases for legacy tool names (D1).

## Before changing this component
This is the highest-blast-radius component. Before any schema change: identify all consumers (services, gateway, agents, retrieval, API, UI types, tests), update them and their CLAUDE files, update [docs/contracts](../../docs/contracts/CLAUDE.md), rerun the full contract suite, and log the change in `docs/architecture/decisions.md`.

## Execution & verification
Type check + unit tests, then run [tests/contract](../../tests/contract/CLAUDE.md) across all services/tools. Complete when everything validates and the duplicate-schema grep is clean.
