# agents/ — Orchestrator & Specialist Agents (Shared Runtime Rules)

## Purpose & boundary
The agent layer: one [orchestrator](orchestrator/CLAUDE.md) and six scoped specialists. Agents are LLM-driven Python components that turn questions into tool calls and grounded, provenance-carrying structured results. Agents talk **only** to the [MCP gateway](../mcp/shared-gateway/CLAUDE.md) (for data) and the [Atlatica retrieval API](../knowledge/atlatica/retrieval/CLAUDE.md) (for meaning) — never to services or any datastore directly.

## Links
- Parent: [Root specification](../CLAUDE.md)
- Children: [orchestrator/](orchestrator/CLAUDE.md) · [nse-stress/](nse-stress/CLAUDE.md) · [lms/](lms/CLAUDE.md) · [jira/](jira/CLAUDE.md) · [capital-rwa/](capital-rwa/CLAUDE.md) (incl. RWA movement, D12) · [gsst-hvar/](gsst-hvar/CLAUDE.md) · [release-notes/](release-notes/CLAUDE.md)
- Dependencies: [platform/shared](../platform/shared/CLAUDE.md) (LLM client — the only LLM entry point), [platform/contracts](../platform/contracts/CLAUDE.md) (agent-result schema), [platform/observability](../platform/observability/CLAUDE.md).
- Consumer: [interfaces/api](../interfaces/api/CLAUDE.md) invokes the orchestrator only.

## Governing source documents
- [List of subagents](<../../ChennAI_list of subagents.md>) — scopes, prompt behaviours, thresholds, example outputs (authoritative for each specialist)
- [Hallucination prevention doc](<../../ChennAI_hallucination prevention and data grounding.md>) — the five mechanisms this layer must implement
- [Platform documentation](<../../ChennAI_Credit_Risk_Platform_Documentation.md>) — orchestration flow

## Shared runtime rules (every agent — binding)
1. **Tool-first enforcement is runtime code, not just prompt text**: the agent loop must verify a successful, schema-valid tool result exists before any data claim is synthesized; otherwise the agent returns status `FAILED`/`PARTIAL` with an explicit limitation. Never fall back to LLM training knowledge for live data. The guard is an **injectable dependency** of the runtime so the evaluation suite's self-falsification check can replace it in-process ([tests/evaluation](../tests/evaluation/CLAUDE.md)).
2. **Scoped tools only**: each agent sees exactly its gateway scope (matrix in [mcp/shared-gateway](../mcp/shared-gateway/CLAUDE.md)) plus `lineage.get_metadata` and the retrieval API.
3. **Structured results**: every agent returns the agent-result schema from [platform/contracts](../platform/contracts/CLAUDE.md) — per-claim provenance (`source_system`, `tool`, `as_of_date`, `data_quality`), warnings, limitations, correlation ID. Free-text-only results are invalid.
4. **Failure behaviour**: tool error/empty/stale/invalid → report it precisely (which tool, which system, what state). Ambiguous entity → surface candidates, don't pick. Out-of-domain question → `REFUSED` with redirect hint for the orchestrator.
5. **Formatting**: money numeric in results; display formatting ($B, 2dp; percentages) via [platform/shared](../platform/shared/CLAUDE.md) helpers. Every data claim carries its as-of date.
6. **Read-only**: no agent may call anything mutating; no advice/approvals/predictions/compliance determinations (see [docs/governance](../docs/governance/CLAUDE.md)).
7. All LLM calls via `get_llm_client()`; deterministic test-double injectable for non-live tests.
8. **Complete-data, LLM-side analysis** (root rule 11, decision P11): a data answer always begins with a tool call that returns the **complete** relevant dataset — never a truncated/paginated/pre-ranked subset (LLM-facing tool inputs must not expose truncation/ordering knobs). The **LLM** performs all analysis (top-N, average, median, count, filter, segment, ratio) over that grounded data. There is **no code-side per-query compute engine**; instead the runtime provides ONE generic `calculate` tool (a synthetic runtime tool like `resolve_counterparty`, backed by `simpleeval`) that exposes the grounded `rows` to the model, so aggregates/selections are **exact** — the model never does mental math, transcribes, or miscounts. Domain risk flags (WARNING > 85%, BREACH > 100%) and UI `severity` are still computed **in code from values** (never parsed from prose); band definitions are pinned in the analysis prompt. The LLM layers additional useful analysis on top of these grounded facts.
9. **Natural, human-like conversation with a gentle nudge**: greetings, small-talk, capability, and off-topic questions get a warm, professional reply that politely steers the user back to what the agent can answer with data — never a blunt refusal, never a fabricated figure. Conversational replies carry no data claims and no provenance.
10. **Prefer popular, well-supported libraries** over hand-rolled code (e.g. `simpleeval` for the calculator, `remark-gfm` for markdown tables). Don't reimplement what a mature library does well.

## What must be built later (ordered)
1. A small shared agent runtime (in this directory): the tool-first loop, result assembly/validation, scoping wiring, prompt scaffolding. Specialists are then thin: system prompt + tool scope + domain rules.
2. Six specialists (parallelizable once the runtime + gateway exist; NSE/Stress is built first, in Phase 1 — root §4).
3. The orchestrator last (depends on all specialists).
Expected future layout: `agents/_runtime/` (shared loop) + one package per agent; final layout recorded in decisions.md.

## Non-goals
No direct REST or datastore access, no cross-agent imports (specialists never call each other — only the orchestrator composes), no UI/API concerns, no long-term memory.

## Interfaces
Each agent: input = task/question (+ resolved entities/context from orchestrator); output = agent-result schema. Orchestrator additionally owns the chat-turn interface consumed by [interfaces/api](../interfaces/api/CLAUDE.md).

## Data / grounding / security / observability
Agents own no data. Every step logged with correlation ID; prompts/results logged redacted (no secrets — enforced by [platform/security](../platform/security/CLAUDE.md)).

## Acceptance criteria
- Each specialist passes its integration tests against seeded systems (child files define per-agent assertions).
- Runtime blocks synthesis without a tool result (unit-tested with a doubled LLM that tries to answer without tools).
- All results validate against the agent-result schema.

## Future test expectations
Unit tests (runtime, with LLM doubles), per-agent integration tests ([tests/integration](../tests/integration/CLAUDE.md)), evaluation failure-mode tests, and bounded live-LLM smoke tests for representative flows.

## Phase 3 — MCP client transport + per-agent model (decisions P24, P29)
- **Build:** the shared runtime's gateway client (`agents/_runtime/gateway.py`) gains a **stdio MCP client** path alongside HTTP, env-selected (`GATEWAY_TRANSPORT`); tool-first grounding, provenance, and the guard are unchanged. `run_agent`/specialists accept a **per-agent model** (passed by the orchestrator from the request `agent_models` map, validated against the allowlist); each agent runs on its selected model, defaulting to the configured model.
- **Tests:** an agent drives its tools over stdio MCP with identical structured results (parity vs HTTP); the model actually passed to the LLM client matches the per-agent selection (assert via a doubled client / structured log); grounding + refusal behaviour unchanged.
- **Acceptance:** every specialist works over stdio MCP end-to-end; per-agent model selection is honored; all existing agent tests pass.

## Assumptions & Phase 5+
Assumption: simple ReAct-style loop, sequential tool calls per agent (orchestrator handles cross-agent parallelism). Phase 4 (WS3, P34): specialists gain the new namespaced tools over the enriched data (scopes/prompts extended per domain; complete-data rule unchanged). Phase 5+: BYOA-style agent registry + a dedicated RWA-movement specialist (D12).

## Before changing this component
Runtime or result-schema changes affect all eight agents, the API, and tests: update [platform/contracts](../platform/contracts/CLAUDE.md) first, then children, then [interfaces/api](../interfaces/api/CLAUDE.md).

## Execution & verification
Run runtime unit tests, then each specialist's integration test against seeded systems, then orchestrator end-to-end tests. Complete when all agents return valid, grounded results and refuse correctly out of scope.
