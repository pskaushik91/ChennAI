# ChennAI Proof of Concept — Root Specification & Canonical Index

**This is the canonical entry point.** A Claude Code session started in this directory with the instruction *"Implement this project and ensure all acceptance criteria are met"* must read this file first, then the child `CLAUDE.md` of each component before implementing or changing it, and work autonomously until all applicable acceptance criteria pass.

ChennAI is a **fictional** proof of concept inspired by an enterprise credit-risk agentic-AI architecture. "Bank of Madras", all counterparties, and all data are invented demo material. Nothing here is real bank data, financial advice, or a credit decision.

## 1. What the finished POC is

A locally runnable, modular simulation of an enterprise agentic AI platform for credit-risk operations:

- A polished, browser-based, ChatGPT-style **chat application** (the primary end-user product): a user asks a plain-English credit-risk question and receives a grounded answer with provenance in the same conversation.
- A public **ChennAI query API** backing the chat UI and automated tests.
- An **orchestrator agent** and **six scoped specialist sub-agents** (NSE/Stress, LimMon, JIRA, Capital & RWA — including RWA movement analysis, GSST/HVAR, Release Notes).
- One Phase-1 **shared MCP gateway** with domain-namespaced tools (designed for later split into per-domain MCP servers).
- Six **mock underlying systems**, each an independent FastAPI REST service with its own SQLite database, fully unaware of agents, MCP, and LLMs.
- An **Atlatica** knowledge/lineage layer backed by a lightweight SQLite graph store for semantic grounding, entity resolution, and lineage.
- Small, internally consistent, entirely fictional cross-system sample data.
- Tool-first execution, schema validation, scoped tool access, provenance on every answer, and observable/auditable behaviour.

## 2. Source architecture documents

These live in the workspace root, one level above this directory. They are read-only references; never modify them.

- [ChennAI Credit Risk Platform Documentation](<../ChennAI_Credit_Risk_Platform_Documentation.md>) — overall architecture, layers, request flow
- [Underlying systems exposing REST APIs](<../ChennAI_List of underlying systems exposing REST APIs.md>) — the six source systems
- [MCP architecture design analysis](<../ChennAI_MCP Architecture design analysis.md>) — shared vs. dedicated MCP tradeoff; Phase-1 decision
- [Hallucination prevention and data grounding](<../ChennAI_hallucination prevention and data grounding.md>) — the five grounding mechanisms and tool-description standards
- [List of subagents](<../ChennAI_list of subagents.md>) — agent scopes, prompts, thresholds
- [ATLAS / Atlatica documentation](<../atlas_atlatica_documentation.md>) — knowledge graph and lineage layer

## 3. Component index

| Path | Owns |
|---|---|
| [docs/](docs/CLAUDE.md) | Human-readable documentation: [architecture](docs/architecture/CLAUDE.md), [contracts](docs/contracts/CLAUDE.md), [scenarios](docs/scenarios/CLAUDE.md), [governance](docs/governance/CLAUDE.md) |
| [platform/](platform/CLAUDE.md) | Cross-cutting Python code: [shared](platform/shared/CLAUDE.md) utilities & LLM client, [contracts](platform/contracts/CLAUDE.md) (canonical schemas — the single most depended-on component), [observability](platform/observability/CLAUDE.md), [security](platform/security/CLAUDE.md) |
| [data/](data/CLAUDE.md) | [canonical](data/canonical/CLAUDE.md) entity/reference model and IDs; [seeds](data/seeds/CLAUDE.md) fictional seed-data generation |
| [services/](services/CLAUDE.md) | Six REST source-system simulators: [madrisk-credit](services/madrisk-credit/CLAUDE.md), [stress-analyzer](services/stress-analyzer/CLAUDE.md), [limmon](services/limmon/CLAUDE.md), [marina](services/marina/CLAUDE.md), [atlas-lineage](services/atlas-lineage/CLAUDE.md), [work-management](services/work-management/CLAUDE.md) |
| [knowledge/](knowledge/CLAUDE.md) | [Atlatica](knowledge/atlatica/CLAUDE.md): SQLite-graph [ingestion](knowledge/atlatica/ingestion/CLAUDE.md) and [retrieval](knowledge/atlatica/retrieval/CLAUDE.md) |
| [mcp/](mcp/CLAUDE.md) | [shared-gateway](mcp/shared-gateway/CLAUDE.md) — the only agent-facing adapter to the REST systems |
| [agents/](agents/CLAUDE.md) | [orchestrator](agents/orchestrator/CLAUDE.md) plus specialists: [nse-stress](agents/nse-stress/CLAUDE.md), [limmon](agents/limmon/CLAUDE.md), [jira](agents/jira/CLAUDE.md), [capital-rwa](agents/capital-rwa/CLAUDE.md) (includes RWA movement), [gsst-hvar](agents/gsst-hvar/CLAUDE.md), [release-notes](agents/release-notes/CLAUDE.md) |
| [interfaces/](interfaces/CLAUDE.md) | [api](interfaces/api/CLAUDE.md) — public ChennAI query API; [analyst-ui](interfaces/analyst-ui/CLAUDE.md) — the chat web application |
| [memory/](memory/CLAUDE.md) | Per-conversation chat-memory **libSQL knowledge graph** (nodes/edges + CTEs); orchestrated by the API to make conversations natural |
| [tests/](tests/CLAUDE.md) | Cross-component suites: [contract](tests/contract/CLAUDE.md), [integration](tests/integration/CLAUDE.md), [evaluation](tests/evaluation/CLAUDE.md) |

## 4. Implementation order (phased)

The build is split into two phases. **Phase 1 is a tracer bullet**: the thinnest end-to-end slice through every architectural layer, proving the highest-risk path — a live LLM driving the tool-first agent loop — before breadth is built. Phase 2 completes the platform. In both phases, a component must not be built before the contracts it consumes exist; independent low-risk work (docs, later-stage scaffolding, tests for finished components) may proceed in parallel within a phase.

### Phase 1 — tracer bullet (one service, one agent, live LLM)

1. Minimal canonical IDs and the contracts the slice needs — [data/canonical](data/canonical/CLAUDE.md), [platform/contracts](platform/contracts/CLAUDE.md), [platform/shared](platform/shared/CLAUDE.md)
2. madrisk-credit simulator + a seed subset covering it — [services/madrisk-credit](services/madrisk-credit/CLAUDE.md), [data/seeds](data/seeds/CLAUDE.md)
3. MCP gateway exposing only the `credit_risk.*` tools — [mcp/shared-gateway](mcp/shared-gateway/CLAUDE.md)
4. Shared agent runtime + the NSE/Stress agent — [agents/nse-stress](agents/nse-stress/CLAUDE.md)
5. Minimal query API routing chat turns directly to the NSE/Stress agent (no orchestrator yet) — [interfaces/api](interfaces/api/CLAUDE.md)
6. Minimal chat page (functional; polish deferred to Phase 2) — [interfaces/analyst-ui](interfaces/analyst-ui/CLAUDE.md)

**Phase-1 gate:** a live-LLM smoke test — a plain-English S1 NSE utilization question submitted through the chat page returns a grounded, provenance-carrying answer end to end — plus green contract tests for the slice. If the configured model cannot drive the tool-first loop reliably, stop and resolve the model choice (§6) before starting Phase 2.

### Phase 2 — full platform

7. Remaining contracts and canonical-model breadth
8. Remaining five simulators + full seed data — [services/*](services/CLAUDE.md), [data/seeds](data/seeds/CLAUDE.md)
9. Atlatica ingestion and retrieval — [knowledge/atlatica](knowledge/atlatica/CLAUDE.md)
10. Remaining specialist agents — [agents/*](agents/CLAUDE.md)
11. Orchestrator (replaces the Phase-1 direct route) — [agents/orchestrator](agents/orchestrator/CLAUDE.md)
12. Full public ChennAI query API — [interfaces/api](interfaces/api/CLAUDE.md)
13. Polished chat web application — [interfaces/analyst-ui](interfaces/analyst-ui/CLAUDE.md)
14. Integration, evaluation, observability, live-model testing, browser verification — [tests/*](tests/CLAUDE.md)

### Phase 3 — enhancements (✅ complete — accepted 2026-07-18; see `docs/implementation-status.md`)

A selected slice of the deferred backlog, in dependency order. Each workstream carries its own tests
and acceptance in the owning component `CLAUDE.md`; the overall Phase-3 acceptance is in the handoff.
Decisions **P24–P30** record the design.

15. **Data realism & scale** ([data/*](data/CLAUDE.md), [services/*](services/CLAUDE.md)) — deeper time series, larger entity universe, AI-variance anomaly seeds, and richer per-system data (madrisk PFE/mark-to-market + intraday; stress parameterized shock computation + scenario authoring; lms temporary/pending limits + change-audit history; marina desk-level RWA + Snowflake-style query surface; work Confluence-style documents + comments).
16. **Atlatica: semantic + graph swap** ([knowledge/atlatica](knowledge/atlatica/CLAUDE.md)) — **RAGi** embeddings/semantic search on top of the lexical baseline (P26), **AI Variance** anomaly detection, **incremental ingestion** (P27), and the graph store swapped to **libSQL** (P25) — all behind the unchanged retrieval API.
17. **Real MCP transport** ([mcp/shared-gateway](mcp/shared-gateway/CLAUDE.md)) — add a **stdio (JSON-RPC) MCP server** as the agent path in the running stack, retaining the HTTP tool surface for tests (P24). Full stdio-only replacement and the per-domain split stay Phase 5+.
18. **Streaming + LLM routing** ([interfaces/api](interfaces/api/CLAUDE.md), [agents/orchestrator](agents/orchestrator/CLAUDE.md)) — an SSE endpoint emitting ordered progress events, and an LLM classifier used only when deterministic routing is ambiguous/cross-domain (P28); non-streaming remains the honest fallback.
19. **UI polish + per-agent model selector** ([interfaces/analyst-ui](interfaces/analyst-ui/CLAUDE.md)) — streaming render, conversation-history persistence, a multi-conversation session sidebar, and a pane to pick the model (`gpt-5.4-nano` or `gpt-5.4-mini`) per agent (orchestrator + 6 specialists), sent per session (P29).

**Phase 3 gate (passed 2026-07-18):** the overall end-to-end acceptance in `docs/phase-3-handoff.md` (enriched seeds green,
stdio-MCP + libSQL stack up, all suites + new WS tests green, live smoke, browser flows incl. the model
pane, clean logs, and the P30 terminology grep gate passing — no legacy retrieval/auth-gateway codenames remain).

### Phase 4 — data richness, context & accessibility (✅ complete — accepted & closed 2026-07-20; see `docs/implementation-status.md`)

A selected slice of the deferred backlog (decision **P34**), in dependency order. Detailed build
steps, per-workstream tests, and per-workstream acceptance live in the handoff; the overall Phase-4
end-to-end acceptance is its §8. Decisions **P35–P38** record the design. The platform topology
(ports, both gateway transports, layering) is unchanged in Phase 4.

20. **Multi-currency + FX (WS1)** ([data/*](data/CLAUDE.md), [platform/contracts](platform/contracts/CLAUDE.md), [services/*](services/CLAUDE.md)) — currency reference data + deterministic daily FX series; money-bearing responses gain native currency + FX provenance as **additive** fields (**USD remains the reporting/threshold currency**); marina exposes the FX-rates reporting surface; scenarios S15–S16.
21. **Contextual data enrichment + Atlatica/lineage upgrades (WS2)** ([data/seeds](data/seeds/CLAUDE.md), [services/atlas-lineage](services/atlas-lineage/CLAUDE.md), [knowledge/atlatica](knowledge/atlatica/CLAUDE.md)) — the lineage universe and knowledge graph ingest the enriched world (desks, documents, currencies/FX feed, intraday & audit concepts), deeper lineage chains, richer entity aliases, and AI-variance coverage of the new node types — all behind the unchanged retrieval API; scenario S17 (+ V2 anomaly seeds).
22. **Agent tool-surface expansion (WS3)** ([mcp/shared-gateway](mcp/shared-gateway/CLAUDE.md), [agents/*](agents/CLAUDE.md)) — the enriched Phase-3/WS1 surfaces are promoted to namespaced gateway tools on **both transports** (HTTP↔stdio parity maintained at the new tool count; partially reverses P31 — the per-domain split itself stays Phase 5+), with specialist scopes and prompts extended per domain.
23. **UI accessibility (WS4)** ([interfaces/analyst-ui](interfaces/analyst-ui/CLAUDE.md)) — axe-driven audit + fixes: zero serious/critical violations, full keyboard operability, aria-live streaming updates, focus management — preserving the brand look (rule 12).

**Phase 4 gate (passed 2026-07-20):** the overall end-to-end acceptance in `docs/phase-4-handoff.md`
§8 — deterministic enriched seeds incl. FX + lineage (byte-identical), 223 pytest + 13 vitest + 23
Playwright green, expanded tool parity on both transports (15→22), live smoke (5 turns: S1/S15/S16/
S17/limitation, model `gpt-5.4-nano`), browser flows incl. the axe (zero serious/critical) and
keyboard-only checks, clean logs, P30 grep gate clean.

### Phase 5+ backlog (recorded, not scheduled)

Full stdio-only MCP replacement + per-domain MCP servers (D1 aliases, per-domain credentials/audit);
BYOA agent registry + a dedicated RWA-movement agent (D12); quality-gate infra (CI, coverage floor,
load smoke, visual regression, OpenAPI schema-drift snapshots); the D5 governance layer (MadAuth
JWT, Quill, MRM/NAC — would amend rule 10); infra (Docker, Kafka, Redis, Kubernetes, cloud); a
dedicated graph DB (Neo4j) if scale outgrows libSQL; OpenTelemetry; versioned contract packaging;
chaos-style fault runs + live-LLM adversarial probes; service feature depth (four-eyes limit
workflow, live user-authored stress runs, worklogs/edit history, tick-level feeds, position-level
attribution, multi-release publishing, counterparty-level RWA drill-down, learned retrieval
ranking, streaming ingestion); rate limiting / authn; cross-session user history; docs site.

## 5. Hard architectural rules (apply everywhere)

1. **Lego principle.** Components are modular and replaceable. No component may import another component's persistence layer or internal modules; only public interfaces (REST, MCP tools, retrieval API, shared contract package).
2. **Layered access.** Agents never query any datastore directly (including the Atlatica graph store). The MCP gateway is the only agent-facing adapter to REST systems. The Atlatica retrieval service is the only agent-facing adapter to the knowledge graph store. The chat UI calls only the public ChennAI API.
3. **Tool-first answers.** Every live-data claim must come from a tool/API result. If a required tool is unavailable, empty, stale, or invalid, the agent explicitly reports the limitation; it never fills gaps with LLM training knowledge. No claimed hallucination prevention is absolute — the POC implements explicit controls, evidence, provenance, and failure reporting.
4. **Provenance everywhere.** Every final response carries source system(s), tool/API provenance, as-of date, data-quality state, and correlation/request ID where applicable.
5. **Atlatica is context, not data.** It provides definitions, entity resolution, ownership, lineage, and semantic context. It never replaces live data APIs.
6. **Narrow agents.** Each specialist stays in its domain with only its assigned tools. The orchestrator decomposes cross-domain questions, runs safe parallel lookups, and synthesizes only grounded sub-agent results.
7. **Schema validation.** All REST and MCP tool responses are validated against the schemas in [platform/contracts](platform/contracts/CLAUDE.md).
8. **Read-only, no advice.** No financial advice, credit decisions, approvals, limit modifications, production deployment, regulatory compliance determinations, or autonomous write actions.
9. **Tech stack.** Python + FastAPI for all backend services, agents, MCP gateway, seeding, and contracts. React + TypeScript for the chat UI. Separate SQLite DB per source-system simulator. Atlatica's knowledge graph is its own private SQLite/libSQL database (nodes/edges tables, recursive CTEs for traversal — Phase 1–2 use SQLite; **Phase 3 swaps to libSQL, P25**). No Kafka, Redis, Kubernetes, auth providers, or cloud infra — those are future out-of-scope options only (a dedicated graph DB such as Neo4j is a Phase 5+ option only if graph needs outgrow libSQL; the retrieval API is the stable interface that makes that swap contained).
10. **No app authentication** in the local POC. This does not weaken secret protection.
11. **Complete-data, LLM-side analysis.** For any analytical question (rankings, averages, counts, filters, segments), a data tool returns the **complete** relevant dataset — never a truncated or pre-ranked subset — and the **LLM** performs the analysis over it. No code-side per-query compute engine is built; the agent runtime provides ONE generic `calculate` tool (safe `simpleeval`, with the grounded `rows` in scope) so aggregates and selections are **exact** without the LLM doing mental math or transcription. Classifications/severity (WARNING/BREACH thresholds) remain code-computed from values, never parsed from prose; the LLM adds insight on top. Agents also answer natural-language/greeting/off-topic turns naturally and gently nudge the user back to answerable data — never a blunt refusal, never a fabricated figure. Prefer popular, well-supported libraries over hand-rolled code. Details: [agents/](agents/CLAUDE.md) shared runtime rules 8–10; decision **P11**.
12. **Look & feel** (chat UI). Sharp, modern, clean, professional. Palette: `#ecad0a` amber, `#209dd7` blue, `#753991` purple, plus grays. AVOID generic "AI-generated" tells — no background gradients, no purple backgrounds, no gradient buttons, no panels/cards with a single accent border down one side. Details: [interfaces/analyst-ui](interfaces/analyst-ui/CLAUDE.md).

## 6. LLM configuration and secrets

- `ChennAI/.env` (already present) is the local configuration source for `OPENAI_API_KEY`, `OPENAI_MODEL`, and optional `OPENAI_BASE_URL`. **Treat it as opaque.** Never print, log, echo, commit, or embed its values anywhere — not in terminal output, test output, error messages, generated docs, browser views, or source control.
- All LLM access goes through one OpenAI-compatible client in [platform/shared](platform/shared/CLAUDE.md), configured only from environment/.env. Never hard-code a provider endpoint or key.
- **The model is a configuration choice, not a hard requirement.** The final model is selected when live testing actually requires it (the Phase-1 gate, §4). If the configured model proves unable to drive the tool-first loop reliably, changing `OPENAI_MODEL` is a legitimate fix — record the change and the evidence in `docs/architecture/decisions.md`. What remains prohibited: silently switching models mid-run, hard-coding any model name in source, or claiming live acceptance passed with a mock.
- If the configured live endpoint is unavailable: retry and diagnose reasonably, complete all non-live checks, record a precise external blocker. Never claim live-LLM acceptance passed without real calls.
- Deterministic test doubles are fine for unit/contract tests where LLM behaviour is not under test. **Final end-to-end acceptance requires real calls through the configured client and the configured model, and the acceptance report must name the model actually used.** Mock LLMs are not sufficient for final acceptance.
- Before the first source-control action, ensure `.env` is covered by `.gitignore`. Never force-add it.

## 7. Autonomous execution protocol

When told *"Implement this project and ensure all acceptance criteria are met"*:

1. Read this file, then the applicable child `CLAUDE.md` before implementing or changing each component.
2. Follow the implementation order in §4; parallelize only independent low-risk work.
3. Make reasonable, conservative decisions where details are unspecified; record material decisions in `docs/architecture/decisions.md` and continue.
4. Do **not** pause for ordinary engineering choices, naming, library selection within the prescribed stack, formatting, routine debugging, or test failures.
5. Pause **only** for genuinely unsafe, irreversible, externally consequential, or secret-related actions that local specifications cannot resolve.
6. Implement one coherent vertical slice at a time; run relevant checks immediately; fix failures; continue. Never merely write tests without running them.
7. Never mark a component complete while an acceptance-path feature is stubbed, skipped, mocked in production code, or known broken.
8. Maintain an implementation-status record at `docs/implementation-status.md`: completed milestones, current assumptions, checks run, remaining external blockers.
9. Never expose `.env` values, API keys, authorization headers, or secret-bearing configuration anywhere (see §6).
10. Ensure `.env` is git-ignored before any source-control action.

### Continuous verification (after each component change)

- Run formatting, type checking, and the smallest relevant automated test set.
- Run contract tests whenever a public REST, MCP, agent-result, or knowledge-retrieval schema changes.
- Start affected services and verify health/readiness endpoints.
- Exercise changed APIs through their public interface; never validate source systems by reading SQLite directly.
- Fix failures before moving on unless the failure is a documented external-dependency blocker.

## 8. Final end-to-end acceptance

This is the end-of-Phase-2 acceptance; the Phase-1 gate (§4) must have passed first. Before declaring the POC complete:

1. Create and load the fictional cross-system seed data ([data/seeds](data/seeds/CLAUDE.md)).
2. Start all required local services via a single documented entry point (e.g. `make dev-up`): six simulators, Atlatica retrieval (over its ingested graph store), MCP gateway, public API, chat web app.
3. Verify source-system REST APIs, Atlatica ingestion/retrieval, MCP tool discovery and execution, every specialist agent, and orchestrator synthesis.
4. Run the full contract, integration, end-to-end, and evaluation suites ([tests/](tests/CLAUDE.md)).
5. Run live, bounded end-to-end smoke tests using the configured model and existing `.env`, on fictional POC data only.
6. Open the chat webpage and use browser automation (prefer Playwright) to verify real user-facing behaviour.
7. Confirm the initial page is usable, polished, and free of browser-console errors.
8. Submit a plain-English NSE utilization question; confirm the user message and grounded assistant answer both appear in the conversation.
9. Confirm the answer is readable and displays provenance, source/tool attribution, as-of date, and data-quality state.
10. Submit an LimMon breach question; confirm breach severity is clearly presented.
11. Submit a cross-domain question requiring multiple specialists; confirm the combined answer remains traceable by source.
12. Submit an ambiguous/stale/unavailable/malformed-data scenario; confirm the chat shows an honest limitation, never a fake success.
13. Confirm "New chat" resets conversation state.
14. Confirm no raw API payloads, stack traces, credentials, or secrets appear in the interface or browser console.
15. Verify server logs contain no unhandled errors and no leaked credentials.
16. Stop local test processes cleanly unless the user asked for a running environment.

The final acceptance report must distinguish: checks that passed; live-model calls actually executed; browser flows actually executed; known external blockers. **Do not report full completion if any required acceptance check has not run or has failed.**

## 9. Global POC decisions and recorded source-document inconsistencies

These are binding POC assumptions. Original terminology is preserved as compatibility context; do not silently invent further changes.

| # | Source-doc item | POC decision |
|---|---|---|
| D1 | `getMadRiskData` vs `getCreditRiskData` (same MadRisk tool, two names across docs) | Namespaced tool names (see [mcp/shared-gateway](mcp/shared-gateway/CLAUDE.md)): `credit_risk.get_nse` etc. Legacy names recorded as future compatibility aliases only. |
| D2 | "RNA Agent" in one diagram vs "RWA Agent" elsewhere | Treated as a typo; the scope is **RWA**, implemented inside [agents/capital-rwa](agents/capital-rwa/CLAUDE.md) (see D12). |
| D3 | Marina described as REST API in one doc, "Snowflake/S3" in another | POC: Marina is a REST simulator over SQLite ([services/marina](services/marina/CLAUDE.md)). Snowflake is production-only context. |
| D4 | GSST data attributed to both Stress Analyzer and Marina | Scenario definitions/runs live in stress-analyzer; aggregated GSST/HVAR/RWA/capital reporting lives in marina. The GSST/HVAR agent may consult both via its tools. |
| D5 | MadAuth JWT, Quill, LimMon, MRM/NAC governance | Production concepts, documented in [docs/governance](docs/governance/CLAUDE.md); the POC implements no auth and no governance workflow. |
| D6 | RAGi vector-DB RAG | Phase 1–2: deterministic lexical retrieval only. **Phase 3 (P26):** RAGi = embeddings/semantic retrieval on top of the lexical baseline, which remains the deterministic fallback. |
| D7 | UI called `madrisk-agent-ui` | POC UI lives at [interfaces/analyst-ui](interfaces/analyst-ui/CLAUDE.md). |
| D8 | Phase-1 shared MCP vs dedicated per-domain MCPs | Shared gateway now, with namespaced tools so later extraction is straightforward — per the tradeoff analysis doc. Dedicated servers are a deliberate future migration, not part of this scaffold. |
| D9 | Sample "uplift 0.48%" for stressed NSE 3.1B vs base 2.09B | Arithmetic typo in source. More generally: all source-doc figures are **illustrative only**; seed data is generated property-based with reconciliation invariants (stressed results must reconcile to base). |
| D10 | Real institution names (Goldman Sachs, Deutsche Bank, Barclays) in examples | Seed data uses clearly fictional demo entities whose aliases include those business names for entity-resolution demos (see [data/canonical](data/canonical/CLAUDE.md)). All data is fabricated. |
| D11 | Source docs show single worked examples per system | POC generates a realistic, MNC-bank-like dataset with **no hard record cap** — sized as the smallest dataset satisfying the scale spec in [data/seeds](data/seeds/CLAUDE.md) (daily history dominates; single-digit thousands of logical rows expected) — and **no pinned figures**. Scenarios are defined by characteristics/invariants ([docs/scenarios](docs/scenarios/CLAUDE.md)); the seed generator emits an **expectations manifest** mapping each scenario to concrete generated records, and all tests/demos assert against that manifest. |
| D12 | Source doc lists separate "Capital & RWA" and "RWA Movement" agents, both backed by the same marina RWA data | Merged into one **Capital & RWA agent** owning broad ratios *and* movement/driver analysis — two specialists with near-identical tool scopes would create orchestrator routing ambiguity. A dedicated movement agent is a Phase 5+ split only if routing quality demands it. |

**Canonical POC constants** (full definitions in [data/canonical](data/canonical/CLAUDE.md)): anchor as-of date `2026-07-01` (with 60–90 days daily history and 4–6 quarters behind it); utilization thresholds warn > 85%, breach > 100%; money stored numerically in USD, formatted only at the response layer (Phase 4 WS1 adds native currency + FX provenance as additive fields — USD remains the reporting/threshold currency); correlation ID header `X-Correlation-ID`; data-quality states `COMPLETE | PARTIAL | STALE`. Default local ports: simulators 8101–8106 (madrisk-credit, stress-analyzer, lms, marina, atlas-lineage, work-management), Atlatica retrieval 8200, MCP gateway 8300, public API 8400, chat UI dev server 5173.

## 10. Before changing this file

- This is the canonical index: any directory added/removed/renamed must be reflected here and in the affected parent/child `CLAUDE.md` files.
- Changes to hard rules (§5), LLM policy (§6), or acceptance (§8) ripple into nearly every child file — update them.
- Never touch `.env` or the architecture reference documents outside `ChennAI/`.
