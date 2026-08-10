# ChennAI — Root Specification & Canonical Index

**This is the canonical entry point.** Read this file first, then the `CLAUDE.md` of each component
you are about to change.

ChennAI is an enterprise credit-risk platform with an agentic-AI architecture. "Bank of Madras", all
counterparties, and all data are invented demo material. Nothing here is real bank data, financial
advice, or a credit decision.

## 1. What it is

A locally runnable, modular enterprise credit-risk platform built on agentic AI:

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
- Internally consistent, entirely fictional cross-system sample data.
- Tool-first execution, schema validation, scoped tool access, provenance on every answer, and
  observable, auditable behaviour.

**Status:** Phases 1–4 are complete and accepted. Milestones, assumptions, and open blockers live in
[docs/implementation-status.md](docs/implementation-status.md); the per-phase build plans and their
acceptance records are in `docs/phase-2/3/4-handoff.md`; every material decision is in
[docs/architecture/decisions.md](docs/architecture/decisions.md).

## 2. Component index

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
| [tests/](tests/CLAUDE.md) | Contract, integration, and evaluation suites plus live-LLM and browser acceptance, and the end-to-end acceptance checklist |
| [docs/](docs/CLAUDE.md) | Decisions, implementation status, [scenarios](docs/scenarios.md), the generated [tool catalogue](docs/contracts/tool-catalogue.md), governance |

## 3. Hard architectural rules (apply everywhere)

1. **Lego principle.** Components are modular and replaceable. No component may import another's
   persistence layer or internal modules — only public interfaces (REST, MCP tools, the retrieval
   API, the shared contract package).
2. **Layered access.** Agents never query any datastore directly, including the Atlatica graph store.
   The MCP gateway is the only agent-facing adapter to REST systems; the Atlatica retrieval service is
   the only agent-facing adapter to the knowledge graph. The chat UI calls only the public API.
3. **Tool-first answers.** Every live-data claim must come from a tool/API result. If a required tool
   is unavailable, empty, stale, or invalid, the agent explicitly reports the limitation — it never
   fills gaps with LLM training knowledge. No claimed hallucination prevention is absolute; the
   platform implements explicit controls, evidence, provenance, and failure reporting, and says so.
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
10. **App authentication.** The chat UI carries a **client-side demo sign-in gate** (fixed demo
    credentials, a `sessionStorage` flag) whose only purpose is to present a realistic landing page.
    It is **not a security control** and must never be described as one (**P48**). Real authn/authz
    remains Phase 5+. This does not weaken secret protection.
11. **Complete-data, LLM-side analysis.** For any analytical question (rankings, averages, counts,
    filters, segments) a data tool returns the **complete** relevant dataset — never truncated or
    pre-ranked — and the **LLM** performs the analysis over it, using the runtime's one generic
    `calculate` tool so aggregates are exact. Classifications and severity thresholds stay
    code-computed from values, never parsed from prose. Agents answer greetings and off-topic turns
    naturally and nudge back to answerable data — never a blunt refusal, never a fabricated figure.
    Prefer popular, well-supported libraries over hand-rolled code. Details: [agents/](agents/CLAUDE.md);
    decision P11.
12. **Look & feel** (chat UI). Sharp, modern, clean, professional. Palette `#ecad0a` amber, `#209dd7`
    blue, `#753991` purple, plus grays. AVOID generic "AI-generated" tells — no background gradients,
    no purple backgrounds, no gradient buttons, no panels with a single accent border down one side.
    Details: [interfaces/](interfaces/CLAUDE.md).

## 4. LLM configuration and secrets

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

## 5. Working protocol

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

**After each component change:** run formatting, type checking, and the smallest relevant test set —
contract tests whenever a public REST, MCP, agent-result, or knowledge-retrieval schema changes, and
`make gen` when the tool registry, an agent's tool scope, or a service route changes (the contract
suite fails on stale generated artifacts). Start affected services, verify health/readiness, and
exercise changed APIs through their public interface; never validate a source system by reading
SQLite directly.

## 6. Final end-to-end acceptance

The full checklist — seed and start the stack, verify every layer, run all suites, run the bounded
live-LLM smoke, then drive the real chat page with Playwright — lives with its owner in
[tests/](tests/CLAUDE.md).

Two rules are binding here: final acceptance requires **real calls through the configured model**
(never a mock), and the report must distinguish checks that passed, live-model calls actually
executed, browser flows actually executed, and known external blockers. **Do not report full
completion if any required check has not run or has failed.**

## 7. Recorded decisions and canonical constants

Decisions **D1–D12** reconcile contradictions in the upstream source documents and are binding; the
**P1…** series records every material implementation decision since. All of them, with full context,
live in [docs/architecture/decisions.md](docs/architecture/decisions.md) — cite them by ID and, when
changing one, grep for the ID and update everything that cites it.

Canonical constants are defined once, next to what owns them: dates, IDs, and the seed scale spec in
[data/](data/CLAUDE.md) (calendar constants in `platform/chennai_platform/shared/calendar.py`);
utilization thresholds in [agents/](agents/CLAUDE.md); the response envelope, correlation-ID header,
and data-quality states in [platform/](platform/CLAUDE.md); ports in [README.md](README.md).

## 8. Phase 5+ backlog (recorded, not scheduled)

Tentatively planned, none of it scheduled: per-domain MCP servers and full stdio-only replacement; a
BYOA agent registry and a dedicated RWA-movement agent; quality-gate infra (CI, coverage floor, load
smoke, visual regression, schema-drift snapshots); the real auth/governance layer; async chat-memory
access; infra (Docker, Kafka, Redis, Kubernetes, cloud) and a dedicated graph DB if scale outgrows
libSQL; OpenTelemetry; versioned contract packaging; chaos-style fault runs and live-LLM adversarial
probes; deeper service features; rate limiting; cross-session user history; a docs site. Options that
were assessed and rejected are recorded in
[docs/architecture/decisions.md](docs/architecture/decisions.md).

## 9. Before changing this file

This is the canonical index: any directory added, removed, or renamed must be reflected in §2 and in
the affected component `CLAUDE.md`. Changes to the hard rules (§3), the LLM policy (§4), or acceptance
(§6) ripple into nearly every component file — update them. Never modify `.env` or the read-only
architecture reference documents outside `ChennAI/`.
