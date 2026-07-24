# docs/contracts/ — Contract Documentation (Human-Readable)

## Purpose & boundary
Human-readable documentation of every public contract in the POC: REST endpoint conventions, MCP tool catalogue, agent-result schema, knowledge-retrieval API, and the UI↔API chat contract. **Documentation only** — the machine-authoritative schemas live in [platform/contracts](../../platform/contracts/CLAUDE.md); if the two disagree, `platform/contracts` wins and this directory must be corrected.

## Links
- Parent: [docs/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Documents: [platform/contracts](../../platform/contracts/CLAUDE.md), [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md) tool registry, [interfaces/api](../../interfaces/api/CLAUDE.md) chat contract, [knowledge/atlatica/retrieval](../../knowledge/atlatica/retrieval/CLAUDE.md) API.

## Governing source documents
- [Hallucination prevention doc](<../../../ChennAI_hallucination prevention and data grounding.md>) — tool description standard (positive uses, exclusions, typed schemas)
- [Underlying systems doc](<../../../ChennAI_List of underlying systems exposing REST APIs.md>) — per-system data categories

## What must be built later (ordered)
1. `rest-conventions.md` — versioning (`/api/v1/...`), health/readiness, error shape, pagination/filtering, response envelope (`as_of_date`, `source_system`, `data_quality`, `correlation_id`).
2. `tool-catalogue.md` — every MCP tool: namespace, purpose, when NOT to use, input/output schema summary, provenance fields, error semantics; records decision D1 (legacy `getMadRiskData`/`getCreditRiskData` names as future aliases only).
3. `agent-results.md` — the structured sub-agent result schema and orchestrator synthesis contract.
4. `chat-api.md` — the UI↔API contract (message, provenance block, warnings, error states, optional progress/streaming events).

## Non-goals
No JSON Schema/Pydantic/OpenAPI files here; no invention of new contract fields (propose in `platform/contracts` first).

## Interfaces
Markdown only, one file per contract family as above.

## Data / grounding / security
Examples use only canonical fictional IDs from [data/canonical](../../data/canonical/CLAUDE.md). No secrets, no real data.

## Acceptance criteria
- Each of the four files exists and matches the implemented schemas field-for-field at final acceptance.
- Tool catalogue lists exactly the tools the gateway actually registers.

## Future test expectations
Docs link-check; final-acceptance spot check that documented fields match `platform/contracts` definitions.

## Assumptions & Phase 5+
Assumption: manual sync with `platform/contracts` is acceptable at POC scale. Phase 3 adds new contract shapes (agent_models, SSE progress events, retrieval semantic/variance, WS4 fields) — document them here as they land. Phase 5+: generate these docs from the schema source.

## Before changing this component
Never change these docs alone — change [platform/contracts](../../platform/contracts/CLAUDE.md) first, then mirror here, then update dependent component CLAUDE files.

## Execution & verification
Diff the documented field lists against the implemented contract models; run the docs link-check. Complete when documentation and implementation are consistent.
