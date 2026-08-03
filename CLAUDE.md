# ChennAI Proof of Concept — Root Specification & Canonical Index

**This is the canonical entry point.** Read this file first, then the `CLAUDE.md` of each component
you are about to change.

ChennAI is a **fictional** proof of concept inspired by an enterprise credit-risk agentic-AI
architecture. "Bank of Madras", all counterparties, and all data are invented demo material. Nothing
here is real bank data, financial advice, or a credit decision.

## 1. What it is

A locally runnable, modular simulation of an enterprise agentic AI platform for credit-risk
operations:

- A polished, browser-based, ChatGPT-style **chat application** — the primary end-user product. A
  user asks a plain-English credit-risk question and gets a grounded answer with provenance in the
  same conversation.
- A public **ChennAI query API** backing the chat UI and automated tests.
- An **orchestrator agent** and **six scoped specialists** (NSE/Stress, LimMon, JIRA, Capital & RWA
  incl. RWA movement, GSST/HVAR, Release Notes).
- One **shared MCP gateway** with domain-namespaced tools, served over stdio MCP and HTTP.
- Six **mock underlying systems**, each an independent FastAPI service with its own SQLite database,
  fully unaware of agents, MCP, and LLMs.
- An **Atlatica** knowledge/lineage layer over a libSQL graph store for semantic grounding, entity
  resolution, and lineage.
- Small, internally consistent, entirely fictional cross-system sample data.
- Tool-first execution, schema validation, scoped tool access, provenance on every answer, and
  observable, auditable behaviour.

**Status:** Phases 1–4 are complete and accepted. Milestones, assumptions, and open blockers live in
[docs/implementation-status.md](docs/implementation-status.md); the per-phase build plans and their
acceptance records are in `docs/phase-2/3/4-handoff.md`; every material decision is in
[docs/architecture/decisions.md](docs/architecture/decisions.md).

## 2. Source architecture documents

These live one level above this directory. They are **read-only references; never modify them.**

- [ChennAI Credit Risk Platform Documentation](<../ChennAI_Credit_Risk_Platform_Documentation.md>) — architecture, layers, request flow
- [Underlying systems exposing REST APIs](<../ChennAI_List of underlying systems exposing REST APIs.md>) — the six source systems
- [MCP architecture design analysis](<../ChennAI_MCP Architecture design analysis.md>) — shared vs. dedicated MCP tradeoff
- [Hallucination prevention and data grounding](<../ChennAI_hallucination prevention and data grounding.md>) — the five grounding mechanisms, tool-description standard
- [List of subagents](<../ChennAI_list of subagents.md>) — agent scopes, prompts, thresholds
- [ATLAS / Atlatica documentation](<../atlas_atlatica_documentation.md>) — knowledge graph and lineage layer

## 3. Component index

| Path | Owns |
|---|---|
| [platform/](platform/CLAUDE.md) | The shared `chennai_platform` package: **contracts** (the canonical schemas — the most depended-on component), shared utilities + the one LLM client, observability, security |
| [data/](data/CLAUDE.md) | The canonical entity/ID model and the fictional seed generators + expectations manifest |
| [services/](services/CLAUDE.md) | The six REST source-system simulators (ports 8101–8106) |
| [knowledge/](knowledge/CLAUDE.md) | Atlatica — libSQL-graph ingestion and the retrieval service (8200) |
| [mcp/](mcp/CLAUDE.md) | The shared gateway (8300) — the only agent-facing adapter to the REST systems |
| [agents/](agents/CLAUDE.md) | The orchestrator, the six specialists, and the shared agent runtime |
| [interfaces/](interfaces/CLAUDE.md) | The public query API (8400) and the chat web application (5173) |
| [memory/](memory/CLAUDE.md) | The per-conversation chat-memory libSQL graph, orchestrated by the API |
| [tests/](tests/CLAUDE.md) | Contract, integration, and evaluation suites plus live-LLM and browser acceptance |
| [docs/](docs/CLAUDE.md) | Decisions, implementation status, [scenarios](docs/scenarios.md), the generated [tool catalogue](docs/contracts/tool-catalogue.md), governance |

## 4. Hard architectural rules (apply everywhere)

1. **Lego principle.** Components are modular and replaceable. No component may import another's
   persistence layer or internal modules — only public interfaces (REST, MCP tools, the retrieval
   API, the shared contract package).
2. **Layered access.** Agents never query any datastore directly, including the Atlatica graph store.
   The MCP gateway is the only agent-facing adapter to REST systems; the Atlatica retrieval service is
   the only agent-facing adapter to the knowledge graph. The chat UI calls only the public API.
3. **Tool-first answers.** Every live-data claim must come from a tool/API result. If a required tool
   is unavailable, empty, stale, or invalid, the agent explicitly reports the limitation — it never
   fills gaps with LLM training knowledge. No claimed hallucination prevention is absolute; the POC
   implements explicit controls, evidence, provenance, and failure reporting.
4. **Provenance everywhere.** Every final response carries source system(s), tool/API provenance,
   as-of date, data-quality state, and correlation/request ID.
5. **Atlatica is context, not data.** Definitions, entity resolution, ownership, lineage, semantic
   context. It never replaces live data APIs.
6. **Narrow agents.** Each specialist stays in its domain with only its assigned tools. The
   orchestrator decomposes cross-domain questions, runs safe parallel lookups, and synthesizes only
   grounded sub-agent results.
7. **Schema validation.** All REST and MCP responses are validated against
   [platform/contracts](platform/CLAUDE.md).
8. **Read-only, no advice.** No financial advice, credit decisions, approvals, limit modifications,
   production deployment, regulatory compliance determinations, or autonomous write actions.
9. **Tech stack.** Python + FastAPI for all backend services, agents, gateway, seeding, and
   contracts. React + TypeScript for the chat UI. A separate SQLite DB per source-system simulator;
   Atlatica's knowledge graph and the chat memory are their own private libSQL databases (nodes/edges
   + recursive CTEs). No Kafka, Redis, Kubernetes, auth providers, or cloud infra.
10. **No app authentication** in the local POC: no identity provider, no server-side session, no
    token or cookie, no per-user data partition, and an unauthenticated API. The chat UI does carry a
    **client-side demo sign-in gate** (fixed demo credentials, a `sessionStorage` flag) whose only
    purpose is to present a realistic landing page — it is **not a security control** and must never
    be described as one (**P48**). Real authn/authz remains Phase 5+ (§9, D5). This does not weaken
    secret protection.
11. **Complete-data, LLM-side analysis.** For any analytical question (rankings, averages, counts,
    filters, segments) a data tool returns the **complete** relevant dataset — never truncated or
    pre-ranked — and the **LLM** performs the analysis over it. No code-side per-query compute engine
    is built; the agent runtime provides ONE generic `calculate` tool (safe `simpleeval`, with the
    grounded `rows` in scope) so aggregates are **exact** without the LLM doing mental math or
    transcription. Classifications and severity (WARNING/BREACH thresholds) remain code-computed from
    values, never parsed from prose. Agents answer greetings and off-topic turns naturally and gently
    nudge back to answerable data — never a blunt refusal, never a fabricated figure. Prefer popular,
    well-supported libraries over hand-rolled code. Details: [agents/](agents/CLAUDE.md); decision P11.
12. **Look & feel** (chat UI). Sharp, modern, clean, professional. Palette `#ecad0a` amber, `#209dd7`
    blue, `#753991` purple, plus grays. AVOID generic "AI-generated" tells — no background gradients,
    no purple backgrounds, no gradient buttons, no panels with a single accent border down one side.
    Details: [interfaces/](interfaces/CLAUDE.md).

## 5. LLM configuration and secrets

- `ChennAI/.env` is the local configuration source for `OPENAI_API_KEY`, `OPENAI_MODEL`, and optional
  `OPENAI_BASE_URL`. **Treat it as opaque.** Never print, log, echo, commit, or embed its values
  anywhere — not in terminal output, test output, error messages, generated docs, browser views, or
  source control. Ensure it is git-ignored before any source-control action; never force-add it.
- All LLM access goes through the one OpenAI-compatible client in [platform/](platform/CLAUDE.md),
  configured only from environment/.env. Never hard-code a provider endpoint, key, or model name.
- **The model is a configuration choice, not a hard requirement.** If the configured model cannot
  drive the tool-first loop reliably, changing `OPENAI_MODEL` is a legitimate fix — record the change
  and the evidence in `docs/architecture/decisions.md`. What remains prohibited: silently switching
  models mid-run, hard-coding a model name in source, or claiming live acceptance passed with a mock.
- If the configured live endpoint is unavailable: retry and diagnose reasonably, complete all non-live
  checks, and record a precise external blocker. Never claim live-LLM acceptance passed without real
  calls.
- Deterministic test doubles are fine for unit and contract tests. **Final end-to-end acceptance
  requires real calls through the configured client and model, and the acceptance report must name
  the model actually used.**

## 6. Working protocol

1. Read this file, then the applicable component `CLAUDE.md`, before changing that component.
2. Make reasonable, conservative decisions where details are unspecified; record material ones in
   `docs/architecture/decisions.md` and continue.
3. Do **not** pause for ordinary engineering choices, naming, library selection within the stack,
   formatting, routine debugging, or test failures. Pause **only** for genuinely unsafe,
   irreversible, externally consequential, or secret-related actions.
4. Implement one coherent vertical slice at a time; run the relevant checks immediately; fix failures;
   continue. Never merely write tests without running them.
5. Never mark something complete while an acceptance-path feature is stubbed, skipped, mocked in
   production code, or known broken.
6. Keep [docs/implementation-status.md](docs/implementation-status.md) current.

**After each component change:** run formatting, type checking, and the smallest relevant test set.
Run contract tests whenever a public REST, MCP, agent-result, or knowledge-retrieval schema changes.
Run `make gen` when the tool registry, an agent's tool scope, or a service route changes — the
contract suite fails if the generated artifacts are stale. Start affected services and verify
health/readiness. Exercise changed APIs through their public interface; never validate a source system
by reading SQLite directly.

## 7. Final end-to-end acceptance

1. Create and load the fictional cross-system seed data.
2. Start all local services via `make dev-up`: six simulators, Atlatica retrieval, MCP gateway, public
   API, chat web app.
3. Verify source-system REST APIs, Atlatica ingestion/retrieval, MCP tool discovery and execution,
   every specialist, and orchestrator synthesis.
4. Run the full contract, integration, end-to-end, and evaluation suites.
5. Run live, bounded end-to-end smoke tests using the configured model, on fictional data only.
6. Open the chat webpage and use browser automation (prefer Playwright) to verify real user-facing
   behaviour.
7. Confirm the initial page is usable, polished, and free of browser-console errors — including the
   demo sign-in gate, which must itself be polished, keyboard-operable, and axe-clean in both themes
   before the chat is reached.
8. Submit a plain-English NSE utilization question; confirm the user message and the grounded
   assistant answer both appear in the conversation.
9. Confirm the answer is readable and displays provenance, source/tool attribution, as-of date, and
   data-quality state.
10. Submit a LimMon breach question; confirm breach severity is clearly presented.
11. Submit a cross-domain question requiring multiple specialists; confirm the combined answer remains
    traceable by source.
12. Submit an ambiguous/stale/unavailable/malformed-data scenario; confirm the chat shows an honest
    limitation, never a fake success.
13. Confirm "New chat" resets conversation state.
14. Confirm no raw API payloads, stack traces, credentials, or secrets appear in the interface or the
    browser console.
15. Verify server logs contain no unhandled errors and no leaked credentials.
16. Stop local test processes cleanly unless the user asked for a running environment.

The acceptance report must distinguish: checks that passed; live-model calls actually executed;
browser flows actually executed; known external blockers. **Do not report full completion if any
required check has not run or has failed.**

## 8. Recorded source-document decisions

Binding POC assumptions. Original terminology is preserved as compatibility context; do not silently
invent further changes. Later implementation decisions (P1…) are in
[docs/architecture/decisions.md](docs/architecture/decisions.md).

| # | Source-doc item | POC decision |
|---|---|---|
| D1 | `getMadRiskData` vs `getCreditRiskData` (same tool, two names) | Namespaced names (`credit_risk.get_nse` etc.). Legacy names recorded as future compatibility aliases only. |
| D2 | "RNA Agent" in one diagram vs "RWA Agent" elsewhere | A typo; the scope is **RWA**, implemented inside `agents/capital-rwa` (see D12). |
| D3 | Marina as REST API in one doc, "Snowflake/S3" in another | Marina is a REST simulator over SQLite. Snowflake is production-only context. |
| D4 | GSST data attributed to both Stress Analyzer and Marina | Scenario definitions/runs live in stress-analyzer; aggregated GSST/HVAR/RWA/capital reporting lives in marina. The GSST/HVAR agent may consult both. |
| D5 | MadAuth JWT, Quill, MRM/NAC governance | Production auth/governance concepts, documented in [docs/](docs/CLAUDE.md); the POC implements no auth and no governance workflow. **Limit monitoring is NOT in this set — LimMon is fully implemented** (P44). |
| D6 | RAGi vector-DB RAG | RAGi = embeddings/semantic retrieval layered on the deterministic lexical baseline, which remains the fallback. |
| D7 | UI called `madrisk-agent-ui` | The POC UI lives at `interfaces/analyst-ui`. |
| D8 | Phase-1 shared MCP vs dedicated per-domain MCPs | A shared gateway with namespaced tools so later extraction is mechanical. Dedicated servers are a deliberate future migration. |
| D9 | Sample "uplift 0.48%" for stressed NSE 3.1B vs base 2.09B | An arithmetic typo in the source. More generally: **all source-doc figures are illustrative only**; seed data is generated property-based with reconciliation invariants. |
| D10 | Real institution names in examples | Seed data uses clearly fictional demo entities whose **aliases** include those business names, for entity-resolution demos. All data is fabricated. |
| D11 | Source docs show single worked examples per system | The POC generates a realistic dataset with **no hard record cap** — the smallest satisfying the scale spec — and **no pinned figures**. Scenarios are defined by characteristics/invariants ([docs/scenarios.md](docs/scenarios.md)); the seed generator emits an expectations manifest, and all tests assert against it. |
| D12 | Separate "Capital & RWA" and "RWA Movement" agents over the same data | Merged into one **Capital & RWA agent** owning broad ratios *and* movement analysis — two specialists with near-identical tool scopes would create routing ambiguity. A split is a Phase 5+ option. |

**Canonical constants** (definitions in [data/](data/CLAUDE.md)): anchor as-of date `2026-07-01` with
60–90 days of daily history and 4–6 quarters behind it; **reporting snapshot dates** `2026-04-30`,
`2026-05-31`, `2026-06-30` + the anchor as "current" — every date-stamped system carries complete data
on all four so trend questions reconcile across systems (**P41**; defined once in
`platform/chennai_platform/shared/calendar.py`); utilization thresholds warn > 85%, breach > 100%;
money stored numerically in USD, formatted only at the response layer (native currency + FX provenance
are additive fields; USD remains the reporting/threshold currency); correlation-ID header
`X-Correlation-ID`; data-quality states `COMPLETE | PARTIAL | STALE`. Default local ports: simulators
8101–8106 (madrisk-credit, stress-analyzer, lms, marina, atlas-lineage, work-management), Atlatica
retrieval 8200, MCP gateway 8300, public API 8400, chat UI dev server 5173.

## 9. Phase 5+ backlog (recorded, not scheduled)

Full stdio-only MCP replacement + per-domain MCP servers (D1 aliases, per-domain credentials/audit);
a BYOA agent registry + a dedicated RWA-movement agent (D12); quality-gate infra (CI, coverage floor,
load smoke, visual regression, OpenAPI schema-drift snapshots); the D5 governance layer (MadAuth JWT,
Quill, MRM/NAC — would amend rule 10 again; **P48** already narrowed it to admit the cosmetic demo
sign-in gate, and real authn/authz is still unbuilt); moving all chat-memory calls off the event loop
(the libSQL client is synchronous — **P49**); infra (Docker, Kafka, Redis, Kubernetes, cloud); a dedicated
graph DB (Neo4j) if scale outgrows libSQL; OpenTelemetry; versioned contract packaging; chaos-style
fault runs + live-LLM adversarial probes; service feature depth (four-eyes limit workflow, live
user-authored stress runs, worklogs/edit history, tick-level feeds, position-level attribution,
multi-release publishing, counterparty-level RWA drill-down, learned retrieval ranking, streaming
ingestion); rate limiting / authn; cross-session user history; a docs site.

**Considered and rejected:** migrating the agent layer onto the OpenAI Agents SDK. Its handoffs
cannot carry per-claim provenance (rule 4) and would displace the code-side merge (P14/P23) and the
P45 isolation semantics; its `output_type` would let the LLM author provenance; its Sessions are
superseded by P12/P16; and its top-level `agents` package collides with this repo's. The two real
defects the assessment surfaced were fixed directly instead — see **P47**.

Also **considered and rejected:** migrating the whole LLM layer from `/v1/chat/completions` to
`/v1/responses`. Chat completions is the de-facto provider-portable wire shape (vLLM, Ollama, LiteLLM
and most gateways implement it); Responses is materially OpenAI-specific, so adopting it would trade a
replaceable seam for a locked-in one against rule 1. Its concrete benefits do not apply here either:
server-side web/file search is barred by rule 3, and `previous_response_id` conversation state is
already owned by the P12/P16 memory graph and would move that state to the provider against rule 2.
The cost is not the 8 call sites but the ~13 `ScriptedLLM` doubles and both agent loops, re-opening
the whole deterministic acceptance record. Revisit only as its own phase, and note the Agents-SDK
reasons above do **not** transfer — Responses is a wire API, not an agent framework. See **P50**.

## 10. Before changing this file

This is the canonical index: any directory added, removed, or renamed must be reflected in §3 and in
the affected component `CLAUDE.md`. Changes to the hard rules (§4), the LLM policy (§5), or acceptance
(§7) ripple into nearly every component file — update them. Never touch `.env` or the architecture
reference documents outside `ChennAI/`.
