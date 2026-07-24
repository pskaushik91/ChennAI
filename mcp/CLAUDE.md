# mcp/ — MCP Layer

## Purpose & boundary
Container for the Model Context Protocol layer. The single [shared-gateway/](shared-gateway/CLAUDE.md) is **the only agent-facing adapter to the six REST source systems** (root rule 2). Transport: Phase 1–2 is an HTTP JSON tool server (P2); **Phase 3 adds a stdio (JSON-RPC) MCP server on the same shared gateway, retaining HTTP for tests (P24)**. **Phase 4 (WS3, P34) expands the tool surface on both transports** — the enriched data surfaces are promoted to namespaced tools with HTTP↔stdio parity maintained at the new tool count (partially reverses P31). Dedicated per-domain MCP servers (and full stdio-only replacement) are a deliberate, documented **Phase 5+** migration — **not** part of Phase 3.

## Links
- Parent: [Root specification](../CLAUDE.md)
- Child: [shared-gateway/](shared-gateway/CLAUDE.md)
- Upstream: the six [services/](../services/CLAUDE.md) · Contracts: [platform/contracts](../platform/contracts/CLAUDE.md)
- Consumers: all [agents/](../agents/CLAUDE.md)

## Governing source documents
- [MCP design analysis](<../../ChennAI_MCP Architecture design analysis.md>) — Phase-1 shared decision, namespacing, evolution path
- [Platform documentation](<../../ChennAI_Credit_Risk_Platform_Documentation.md>) — one MCP server wrapping REST APIs as tools
- [Hallucination prevention doc](<../../ChennAI_hallucination prevention and data grounding.md>) — tool-description standard, scoped visibility

## What must be built later
Only the shared gateway (see child). Phase 3 adds the stdio MCP transport on it (P24). If tool count or ownership pressure ever justifies splitting into per-domain servers, that is a **Phase 5+** decision to be recorded in `docs/architecture/decisions.md` — the namespacing rules below make the split mechanical.

## Namespacing rule (binding)
Every tool name is `<domain>.<action>`: domains `credit_risk`, `stress`, `limits`, `marina`, `work`, `lineage`. Each domain maps 1:1 to a future dedicated MCP server and (mostly) 1:1 to a source system. No un-namespaced tools may be registered.

## Non-goals
No dedicated per-domain servers, no write-capable tools, no direct datastore access, no LLM calls inside the MCP layer, no auth (D5).

## Interfaces / data / security / acceptance / tests
All concrete requirements live in [shared-gateway/CLAUDE.md](shared-gateway/CLAUDE.md); this file only fixes the layer boundary and namespacing rule.

## Before changing this component
Adding a domain namespace requires a decisions.md entry and updates to [docs/contracts](../docs/contracts/CLAUDE.md) tool catalogue and agent scopes.

## Execution & verification
Verified entirely through the child's checks plus one structural check: every registered tool name matches `^(credit_risk|stress|limits|marina|work|lineage)\.[a-z_]+$`.
