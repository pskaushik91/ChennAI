# mcp/shared-gateway/ — Phase-1 Shared MCP Gateway

## Purpose & boundary
The single Phase-1 MCP gateway (port **8300**): wraps **only** the six REST source systems as namespaced, schema-validated tools; exposes tool discovery (registry listing) and tool execution; enforces per-agent tool scoping. It is the sole path from agents to source data. It contains no LLM logic, no business synthesis, and no persistence beyond configuration.

## Links
- Parent: [mcp/](../CLAUDE.md) (namespacing rule) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Upstream services: [madrisk-credit](../../services/madrisk-credit/CLAUDE.md), [stress-analyzer](../../services/stress-analyzer/CLAUDE.md), [limmon](../../services/limmon/CLAUDE.md), [marina](../../services/marina/CLAUDE.md), [atlas-lineage](../../services/atlas-lineage/CLAUDE.md), [work-management](../../services/work-management/CLAUDE.md)
- Contracts: [platform/contracts](../../platform/contracts/CLAUDE.md) (tool I/O models, error shape) · Observability: [platform/observability](../../platform/observability/CLAUDE.md) (audit records)
- Consumers: all [agents/](../../agents/CLAUDE.md) per the scoping matrix below.

## Governing source documents
- [MCP design analysis](<../../../ChennAI_MCP Architecture design analysis.md>) — shared Phase-1 gateway, namespaced for later extraction
- [Hallucination prevention doc](<../../../ChennAI_hallucination prevention and data grounding.md>) — tool-description quality standard (positive uses + explicit "Do NOT use for…"), scoped visibility, structured errors
- [Underlying systems doc](<../../../ChennAI_List of underlying systems exposing REST APIs.md>) — legacy tool names being reconciled

## Tool registry (canonical POC set — decision D1)

**Phasing (root §4):** Phase 1 implements the gateway skeleton with only the `credit_risk.*` tools; the remaining namespaces land in Phase 2. The registry/scoping design below applies from day one.
The source docs use both `getMadRiskData` and `getCreditRiskData` for the same MadRisk tool, plus `getLMSLimitData`, `getStressScenario`, `getMarinaData`, `getJiraTickets`, `getAtlasLineage`. **POC decision:** namespaced names below; legacy camelCase names are recorded in [docs/contracts](../../docs/contracts/CLAUDE.md) as future compatibility aliases only — do not implement aliases now.

| Tool | Wraps | Notes |
|---|---|---|
| `credit_risk.get_nse` | madrisk-credit `/nse` | NSE, limit, utilization, collateral |
| `credit_risk.get_exposure_products` | madrisk-credit `/exposure/products` | per-product breakdown |
| `stress.list_scenarios` | stress-analyzer `/scenarios` | catalogue |
| `stress.get_scenario` | stress-analyzer `/scenarios/{id}` + `/results` | definition and/or results per params |
| `limits.get_status` | lms `/limits` | hierarchy + utilization + breach fields |
| `limits.get_breaches` | lms `/breaches` | cross-counterparty breach list |
| `marina.get_capital` | marina `/capital-ratios` (+ `/rwa` summary) | broad ratios |
| `marina.get_hvar` | marina `/hvar` | HVAR |
| `marina.get_gsst` | marina `/gsst` | GSST aggregates |
| `marina.get_rwa` | marina `/rwa` + `/rwa-movement` | detail + movement attribution |
| `work.get_issues` | work-management `/issues`, `/epics` | tickets, epics, blockers |
| `work.get_releases` | work-management `/releases` | release-note data |
| `lineage.get_metadata` | atlas-lineage `/definitions`, `/entity-mappings`, `/lineage`, `/data-quality` | on-demand metadata |

The 8 names required by the root prompt (`credit_risk.get_nse`, `stress.get_scenario`, `limits.get_status`, `marina.get_capital`, `marina.get_hvar`, `marina.get_rwa`, `work.get_issues`, `lineage.get_metadata`) are the mandatory minimum; the additions above stay within approved namespaces (permitted per [mcp/](../CLAUDE.md)). Trim or merge only with a decisions.md entry.

## Tool description standard (every tool, enforced)
Each registered tool must define: natural-language description with **positive use cases AND explicit exclusions** ("Do NOT use for X — use Y"), typed input schema, typed output schema embedding the common envelope (`source_system`, `as_of_date`, `data_quality`, `correlation_id`), and error semantics (structured errors with deterministic codes; upstream failure → `UPSTREAM_UNAVAILABLE`, never a fabricated result).

## Agent scoping matrix (a guardrail, not a security boundary)
Orchestrator: full catalogue (discovery). NSE/Stress: `credit_risk.*`, `stress.*`. LimMon: `limits.*`. JIRA: `work.get_issues`. Capital & RWA (incl. movement, D12): `marina.get_capital`, `marina.get_rwa`. GSST/HVAR: `marina.get_hvar`, `marina.get_gsst`, `stress.get_scenario`. Release Notes: `work.get_issues`, `work.get_releases`. All agents: `lineage.get_metadata`. A tool call from an out-of-scope caller returns a structured scope error and an audit record. **Honesty note:** caller identity is self-declared (the POC has no auth — root rule 10, D5), so scoping guards against *accidental* out-of-scope tool use by an agent loop; it is not a security control and must never be described as one (documented in [docs/governance](../../docs/governance/CLAUDE.md)).

## What must be built later (ordered)
1. Gateway skeleton (FastMCP or equivalent Python MCP server; if a plain FastAPI JSON-RPC shim is chosen instead, record why in decisions.md), health/ready.
2. Tool registry + description standard + scoping matrix (config-driven, not hard-coded per agent).
3. REST adapters per tool: build request from validated input, call the service with correlation ID, validate the response against contract models, wrap in tool output. Validation failure → `MALFORMED_UPSTREAM` error, never passthrough.
4. Audit logging per call ([platform/observability](../../platform/observability/CLAUDE.md)).
5. Contract tests per tool + discovery tests.

## Non-goals
No knowledge-retrieval wrapping (agents call [knowledge/atlatica/retrieval](../../knowledge/atlatica/retrieval/CLAUDE.md) directly), no DB access, no LLM calls, no caching that could serve stale data silently, no write tools, no auth, no dedicated per-domain servers (Phase 5+). Phase 3 adds the stdio MCP transport on this same shared gateway (P24).

## Interfaces
Owns: tool discovery (list) + execution interface and the registry config. Consumes: the six services' `/api/v1` REST APIs per their OpenAPI.

## Data / grounding / security / observability
Owns no data. Grounding duties: schema-validate every upstream response; propagate envelope fields untouched; surface upstream errors/staleness explicitly. Every call audited with caller, tool, outcome, duration, correlation ID. No secrets involved beyond service URLs from config.

## Acceptance criteria
- Discovery returns the full registry with compliant descriptions; scoped listing returns exactly the matrix subset per agent.
- Each tool round-trips its scenario query correctly (S1 via `credit_risk.get_nse`, S2 via `limits.get_status`, etc.).
- Out-of-scope call → structured scope error + audit record. Downed upstream → `UPSTREAM_UNAVAILABLE` (evaluation F1). Malformed upstream → `MALFORMED_UPSTREAM` (F4).
- Tool-name regex from [mcp/](../CLAUDE.md) passes for every registered tool.

## Future test expectations
Contract tests for every tool (I/O schemas, error semantics) in [tests/contract](../../tests/contract/CLAUDE.md); integration tests through agents; evaluation tests F1/F4 target this component. Deterministic; no LLM.

## Phase 3 — real MCP transport (stdio, HTTP retained) — decision P24
- **Build:** wrap the existing tool registry (`gateway_app/registry.py`) in a **stdio (JSON-RPC) MCP server** using the official `mcp` Python SDK, exposing the same 15 namespaced tools, descriptions, scoping matrix, and structured errors. **Keep the HTTP `/tools` surface** so the deterministic tests are unchanged. Transport is env-selected in the agent client (`GATEWAY_TRANSPORT=stdio|http`, default `http`).
- **Tests:** `tests/contract/test_mcp_stdio.py` — MCP discovery lists all 15 tools with compliant descriptions (positive uses + exclusions) and the namespacing regex; MCP `invoke` round-trips each tool with a valid envelope; a scope-denied call returns the MCP error; **HTTP↔stdio payload parity** per tool.
- **Acceptance:** with `GATEWAY_TRANSPORT=stdio`, every specialist drives its tools over stdio MCP end-to-end (S1/S2/cross-domain answers unchanged); the existing HTTP contract suite still passes unchanged; namespacing + scope guard preserved.

## Assumptions & Phase 5+
Assumptions: single process; service base URLs from env/config. Phase 4 (WS3, P34): enriched surfaces promoted to namespaced tools on both transports — parity maintained at the new tool count (partially reverses P31). Phase 5+: full stdio-only replacement of the HTTP surface, per-domain MCP-server extraction, compatibility aliases (D1), per-domain credentials/audit.

## Before changing this component
Tool add/rename/schema change: update [platform/contracts](../../platform/contracts/CLAUDE.md), the scoping matrix, affected agent CLAUDE files, [docs/contracts](../../docs/contracts/CLAUDE.md) catalogue, and rerun tool contract + agent integration tests.

## Execution & verification
Start all six services + gateway; list tools (full + scoped); execute one call per tool asserting scenario figures and envelopes; kill one service and confirm `UPSTREAM_UNAVAILABLE`; run tool contract tests. Complete when all pass and the audit log shows one record per call.
