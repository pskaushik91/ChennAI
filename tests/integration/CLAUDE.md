# tests/integration/ — Integration, End-to-End, Live-LLM & Browser Suites

## Purpose & boundary
Behaviour tests across real component boundaries: every specialist agent against seeded systems, orchestrator multi-agent end-to-end flows, Atlatica ingestion round-trip, public API flows, and the two "real" suites — bounded live-LLM smoke and Playwright browser acceptance. Deterministic by default (LLM doubles); live/browser tiers run last.

## Links
- Parent: [tests/](../CLAUDE.md) (harness, live-LLM rules) · Root: [../../CLAUDE.md](../../CLAUDE.md) (§8 acceptance)
- Ground truth: [docs/scenarios](../../docs/scenarios/CLAUDE.md) S1–S9 · Subjects: [agents/*](../../agents/CLAUDE.md), [knowledge/atlatica](../../knowledge/atlatica/CLAUDE.md), [interfaces/api](../../interfaces/api/CLAUDE.md), [interfaces/analyst-ui](../../interfaces/analyst-ui/CLAUDE.md)

## Governing source documents
- [List of subagents](<../../../ChennAI_list of subagents.md>) — expected agent behaviours; root §8 — the browser checklist

## What must be built later (ordered)
1. **Seed-consistency gate**: referential integrity, scenario-characteristic invariants, and expectations-manifest validation run first (fail fast if data is wrong or a scenario has no manifest entry).
2. **Ingestion round-trip**: atlas-lineage export → graph-store counts match; S5 chain traversable; idempotency.
3. **Per-agent suites** (LLM double): each specialist's acceptance assertions from its CLAUDE.md (S1 for nse-stress, S2 for lms, S4 for capital-rwa/rwa, S3/S4 for gsst-hvar, S6 for jira/release-notes), including refusal probes and provenance validation.
4. **Orchestrator end-to-end** (LLM double): S7–S9 cross-domain decomposition/synthesis with per-claim traceability; ambiguity clarification (F2 handoff with evaluation/).
5. **API flows**: chat contract round-trips for S1/S2/cross-domain; correlation-ID propagation assertion across all log streams; leak checks.
6. **UI component tests**: rendering, provenance block, badges, limitation states (mocked API).
7. **Live-LLM smoke** (the real configured model, per [tests/](../CLAUDE.md) rules): S1, one cross-domain, one limitation — through the full stack via the public API.
8. **Browser acceptance** (Playwright): automates root §8 items 6–14 — page loads clean, S1 question → grounded answer with provenance in-conversation, S2 breach severity visible, cross-domain traceability, failure honesty, New chat reset, console/error/secret checks.

## Non-goals
No schema-only assertions (contract suite), no direct datastore validation of business facts (public interfaces only; graph-store counts allowed solely inside the ingestion round-trip check), no performance testing.

## Interfaces
Consumes all public interfaces via the shared harness; owns the Playwright project and live-smoke runner.

## Data / grounding / security
All expected values come from the seed expectations manifest; the characteristics/invariants they satisfy come from [docs/scenarios](../../docs/scenarios/CLAUDE.md). Live smoke uses env config only; browser suite asserts no secrets/raw payloads/stack traces in DOM or console; log-leak scan after runs.

## Acceptance criteria
- Deterministic tiers green across all agents, orchestrator, API, UI components.
- Live smoke executed with the real configured model (calls logged in the acceptance report) — or a precisely documented external blocker.
- Browser suite green, covering every root §8 UI item, with console clean.

## Future test expectations
Playwright traces/screenshots retained per run for the acceptance report.

## Phase 3 — new integration + browser coverage
- **Atlatica (WS2):** semantic/paraphrase recall beats lexical; AI-variance surfaces seeded anomalies; incremental ingest ≡ full rebuild; behaviour unchanged on the libSQL store.
- **MCP (WS1):** an agent drives tools over stdio MCP end-to-end with results identical to HTTP.
- **Streaming + routing (WS3):** SSE emits the ordered progress events then the final payload (LLM double); the LLM classifier routes ambiguous/cross-domain turns and falls back to deterministic on error.
- **Model selection (WS5):** the API rejects a disallowed model; per-agent selection reaches the right agent.
- **Browser (Playwright, live):** model pane lists orchestrator + 6 agents and applies per-agent nano/mini; multi-conversation sidebar + history persistence; streaming renders progressively; all Phase-2 flows still pass; zero console errors; no secrets/raw payloads.
- **Acceptance:** deterministic tiers green; live smoke + browser flows executed and reported.

## Assumptions & Phase 5+
Assumptions: pytest(+asyncio), Playwright (Chromium) available locally; if Playwright cannot run, record a blocker — do not fake browser verification. Phase 5+: visual regression, CI parallelization.

## Before changing this component
Expectation changes must originate in docs/scenarios + seeds or component CLAUDE files; keep the live suite bounded — additions need a decisions.md entry.

## Execution & verification
Order: seed gate → round-trip → agents → orchestrator → API → UI components (all in `make test`), then `make acceptance` for live + browser. Complete when green and the acceptance report lists executed live calls and browser flows.
