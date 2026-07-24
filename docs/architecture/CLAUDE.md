# docs/architecture/ — Architecture Records & Decision Log

## Purpose & boundary
Holds the POC's architecture overview, component/port map, request-flow description, and the running decision log (`decisions.md`). This is where "why it is built this way" lives; component behaviour specs live in each component's `CLAUDE.md`.

## Links
- Parent: [docs/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Depends on: [platform/contracts](../../platform/contracts/CLAUDE.md) (documents its schemas), [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md) (documents the tool registry and the Phase-3 split path).

## Governing source documents
- [Platform documentation](<../../../ChennAI_Credit_Risk_Platform_Documentation.md>) — layers and flow
- [MCP design analysis](<../../../ChennAI_MCP Architecture design analysis.md>) — shared-vs-dedicated MCP evolution path
- [Atlatica documentation](<../../../atlas_atlatica_documentation.md>) — two-layer answer pattern

## What must be built later (ordered)
1. `decisions.md` — ADR log seeded with root §9 decisions D1–D12; every later material decision appended with date, context, decision, consequences.
2. `overview.md` — one-page component diagram (Mermaid), port map, and the end-to-end request flow (UI → API → orchestrator → agents → MCP → REST services; Atlatica consulted for resolution/definitions).
3. `mcp-evolution.md` — short note on the Phase-1 shared gateway and the documented Phase-3+ per-domain split path (future only).

## Non-goals
No code, no schemas, no new architectural inventions — decisions must trace to the source docs or be logged as explicit POC assumptions.

## Interfaces
Markdown only. `decisions.md` is the authoritative decision record cited by other CLAUDE files.

## Data / grounding / security
Fictional examples only; no secrets. Diagrams must show the layered-access rules from root §5 accurately (agents never touch DBs directly).

## Acceptance criteria
- `decisions.md` exists before Phase-1 step 2 begins (root §4) and contains D1–D12 plus all later material decisions.
- `overview.md` matches the actually implemented ports, components, and flow.

## Future test expectations
Included in the docs link-check. Human review that diagrams match reality during final acceptance.

## Assumptions & roadmap (Phase 3 / Phase 4 / Phase 5+)
ADR format is freeform Markdown, one section per decision. Phase 3: RAGi/vector retrieval, the libSQL graph, the stdio MCP transport, SSE + LLM routing, and per-agent model selection are recorded (P24–P30). Phase 4 (P34; see `../phase-4-handoff.md`): multi-currency/FX, contextual enrichment + Atlatica upgrades, tool-surface expansion, and accessibility — implementation ADRs (P35+) land during the build. Phase 5+: dedicated per-domain MCP servers get ADRs when (if ever) adopted.

## Before changing this component
Changing a recorded decision means updating every `CLAUDE.md` that cites it (grep for the decision ID, e.g. "D1").

## Execution & verification
Verify `decisions.md` includes D1–D12; verify `overview.md` port map matches root §9 constants; run the docs link-check. Complete when both files exist and are accurate against the implemented system.
