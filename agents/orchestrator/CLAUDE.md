# agents/orchestrator/ — Orchestrator Agent

## Purpose & boundary
The chat/API-facing coordinator: classifies each user question, resolves entities through Atlatica when relevant, selects specialist agents, decomposes cross-domain requests, runs safe parallel lookups, and synthesizes **only grounded sub-agent results** into one answer with per-claim provenance. It is the single entry point [interfaces/api](../../interfaces/api/CLAUDE.md) invokes. Built **last** among agents (Phase 2, root §4; it replaces the Phase-1 direct API→NSE/Stress route).

## Links
- Parent: [agents/](../CLAUDE.md) (shared runtime rules apply in full) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Depends on: all six specialists ([nse-stress](../nse-stress/CLAUDE.md), [lms](../lms/CLAUDE.md), [jira](../jira/CLAUDE.md), [capital-rwa](../capital-rwa/CLAUDE.md), [gsst-hvar](../gsst-hvar/CLAUDE.md), [release-notes](../release-notes/CLAUDE.md)), [knowledge/atlatica/retrieval](../../knowledge/atlatica/retrieval/CLAUDE.md), [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md) (full-catalogue discovery), [platform/contracts](../../platform/contracts/CLAUDE.md).

## Governing source documents
- [Platform documentation](<../../../ChennAI_Credit_Risk_Platform_Documentation.md>) — step-by-step request flow
- [Hallucination prevention doc](<../../../ChennAI_hallucination prevention and data grounding.md>) — routing via tool descriptions; ATLAS pre-grounding before tool calls
- [Atlatica documentation](<../../../atlas_atlatica_documentation.md>) — two-layer answer pattern

## What must be built later (ordered)
1. **Classification**: data query vs definition/lineage question vs work-tracking vs out-of-scope/chitchat. Out-of-scope → polite grounded refusal (no tools, no invented facts).
2. **Entity resolution**: for questions naming business entities, call retrieval `resolve` first. RESOLVED → pass canonical IDs to specialists. AMBIGUOUS → return a clarification response listing candidates (never auto-pick — evaluation F2). NOT_FOUND → honest limitation.
3. **Routing & decomposition**: map (sub)questions to specialists using their domains and the gateway tool catalogue; decompose cross-domain questions (scenarios S7–S9) into per-agent tasks; run independent tasks in parallel with per-task timeouts.
4. **Synthesis**: merge specialist results into one readable answer, preserving each claim's provenance; never add claims no specialist grounded; conflicting sub-results (F5) → present both with sources, flag the conflict. Partial failures → answer what's grounded + explicit limitation for the rest.
5. **Chat-turn interface** for the API: accepts message + conversation context, returns the full chat contract payload (message, provenance blocks, warnings, limitations, correlation ID, optional progress events).

## Non-goals
No direct data tool calls when a specialist owns the domain (direct calls allowed only for trivial single-tool lookups, per the source doc — if implemented, they follow the same tool-first + provenance rules); no unsupported synthesis; no advice/decisions; no UI formatting beyond structured markdown.

## Interfaces
Owns: the chat-turn API (invoked by [interfaces/api](../../interfaces/api/CLAUDE.md)); consumes: specialist invocation interfaces, retrieval API, gateway discovery.

## Data / grounding / security / observability
Owns no data. Synthesis provenance rule: every claim in the final answer must map to a specialist claim with intact provenance; drop or flag anything else. Full-decomposition trace logged under one correlation ID.

## Acceptance criteria
- S1 (single-domain) routes to NSE/Stress only and returns the grounded warning answer.
- S7–S9 cross-domain questions produce combined answers where every claim is traceable to the right source system.
- F1/F2/F3/F4/F5 produce honest limitation/clarification responses, never fabricated answers.
- All outputs validate against the chat contract; refusals for out-of-scope and advice-seeking questions match [docs/governance](../../docs/governance/CLAUDE.md).

## Future test expectations
Integration tests for routing, decomposition, parallelism, and synthesis (deterministic LLM doubles); evaluation suite for all failure modes; live-LLM smoke test on S1 + one cross-domain question; end-to-end browser tests exercise it through the full stack.

## Phase 3 — progress streaming, LLM routing, per-agent models (decisions P28, P29)
- **Build:** emit **progress events** through a callback (`classifying` → `resolving_entities` → `agent_running:<name>` → `synthesizing` → `final`) consumed by the API's SSE endpoint. Add an **LLM classifier** invoked **only** when deterministic keyword routing is ambiguous/zero-match/cross-domain (extends P15; deterministic stays the fast path and the fallback when the model errors). Thread the request `agent_models` map so each specialist — and the orchestrator's own classify/synthesis — runs on its selected model.
- **Tests:** deterministic routing still fast-paths clear single-domain turns; the LLM classifier (LLM double) routes ambiguous/cross-domain turns and **falls back** to deterministic on model error; progress events fire in order; per-agent model is applied; F2 clarification + P14 code-side merge unchanged.
- **Acceptance:** S1/S7–S9 unchanged; ambiguous/cross-domain routing improved via the LLM classifier; progress visible in the UI; per-agent models honored.

## Assumptions & Phase 5+
Assumptions: conversation context passed per-request (stateless orchestrator); parallel fan-out via asyncio. Phase 5+: direct-call fast-path tuning, multi-MCP client for the per-domain server split.

## Before changing this component
Chat-contract or routing changes ripple to [interfaces/api](../../interfaces/api/CLAUDE.md), the UI, and evaluation tests — contracts first, then here, then consumers; rerun integration + evaluation suites.

## Execution & verification
With full stack seeded and running: execute S1, one of S7–S9, and F2 through the orchestrator's interface; inspect per-claim provenance and the correlation-ID trace; run its test suites. Complete when all pass including evaluation failure modes.
