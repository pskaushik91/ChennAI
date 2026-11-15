# ChennAI Code Refactor Implementation Plan
> Part of **ChennAI** · map: [root CLAUDE.md](CLAUDE.md) · records: [decisions](docs/architecture/decisions.md) · [status](docs/implementation-status.md)

A structural review of the whole codebase against the coding standards in [Appendix A](#appendix-a--the-standards-this-plan-implements),
and the task-by-task plan to close every gap. Written 2026-11-14 against commit `f944fd9` (branch
`mvp`). **§1–§5 and §8 are a point-in-time record (root §9.8) — never edit them to match the
present. §6–§7 are the live tracker: tick the checkboxes as tasks land.**

> **For agentic workers:** implement task-by-task, in phase order; steps use checkbox (`- [ ]`)
> syntax. This repo's practice is `/feature-dev` in auto mode, entering at its implementation phase.
> Read root `CLAUDE.md` and the component `CLAUDE.md` named in each task before touching it.

**Goal:** One definition of every endpoint and constant, one client per external system, one-way
dependencies, a harness readable top to bottom, and goal-shaped prompts — with behaviour unchanged
until the two explicitly behaviour-changing phases at the end.

**Architecture:** Phase 0 adds structural guard tests that fail today, so every later task has a
red-to-green target and the standards stay enforced after the refactor. Phases 1–6 are
behaviour-preserving moves (config → shared scaffolding → agent roster → harness → orchestrator →
API → UI). Phases 7–8 change behaviour (contract additions, prompt rewrites) and are gated by the
live tiers.

**Tech stack:** Python 3.11+ (venv runs 3.14), FastAPI 0.140, Pydantic 2.13, httpx 0.28, OpenAI SDK
2.48 (raw chat-completions; no agent framework — see §1), MCP SDK 1.28, simpleeval, libSQL; React 18
+ TypeScript + Vite; pytest + anyio, vitest, Playwright; ruff.

**Spec:** [Appendix A](#appendix-a--the-standards-this-plan-implements) (the standards, verbatim) plus root [CLAUDE.md](CLAUDE.md) §3 hard rules, which win wherever the two disagree.

## Index
- [Global constraints](#global-constraints)
- [Review focus](#review-focus)
- [1. How the standards map onto this repo](#1-how-the-standards-map-onto-this-repo)
- [2. Findings](#2-findings) — R-01 … R-41, by standard
- [3. Checked and clean](#3-checked-and-clean)
- [4. Defects found in passing](#4-defects-found-in-passing) — BUG-1 … BUG-12
- [5. Target structure](#5-target-structure)
- [6. Tasks](#6-tasks) — Phase 0 … Phase 8
- [7. Definition of done](#7-definition-of-done)
- [8. Considered and not proposed](#8-considered-and-not-proposed)
- [Appendix A — the standards](#appendix-a--the-standards-this-plan-implements)

---

## Global constraints

- **Root hard rules are binding** (root §3): Lego principle, layered access, tool-first, provenance
  everywhere, read-only. No task may move code across a component boundary in a way that makes one
  component import another's internals. `chennai_platform` is the only code two components may share.
- **Phases 1–6 change no behaviour except the listed defect fixes.** No public REST route, MCP
  tool, contract field, SSE event, prompt string, or UI-visible text changes — with exactly the
  exceptions below, each of which is a §4 defect fix, lands as its own step with a failing test
  first, and is recorded in `docs/implementation-status.md`. Any other observable diff belongs in
  Phase 7 or 8. T0.5's prompt and output snapshots are what prove the rest stayed still.

  | Task | Permitted observable change | Defect |
  |---|---|---|
  | T1.2 | An empty `[selectable].models` is a startup error, not a silent default model | BUG-9 |
  | T1.3 | An explicit `db_path` beats `CHAT_MEMORY_DB` | BUG-4 |
  | T2.1 | 422 bodies on the simulators, gateway and retrieval become the canonical error envelope | BUG-1 |
  | T2.2 | A schema-invalid retrieval body is treated as "no result" instead of being passed through | — (root rule 7) |
  | T2.3 | Bad-date message text changes (code stays `VALIDATION_ERROR`); an empty database returns 503 instead of a 1970 date | BUG-1, BUG-8 |
  | T4.6 | A failed cross-source tool names its real source system in the limitation | BUG-5 |
  | T5.2 | The capability manifest recovers after a gateway outage | BUG-3 |
  | T5.3 | The FX sentence appears in a lineage claim only when the chain contains those nodes | BUG-6 |
  | T6.1 | `/ready` stops spawning gateway clients | BUG-2 |
  | T6.2 | `as_of_date` on a multi-date turn is the latest date | BUG-7 |
- **Never edit `.env`**; never print, log or commit a value from it (root §4, §10).
- **No model name, provider endpoint or key in source** (root §4, P61).
- **Contract changes are additive only** (platform/CLAUDE.md) and go contracts → producer → consumer → tests.
- **Run `make gen`** after any change to the tool registry, an agent's tool scope, a service route,
  or a `## ` heading in the two long records; the contract suite fails on stale artifacts.
- **Every material decision gets an ADR** via the `/adr` skill. `P63` is the last recorded ID, so the
  first ADR here is `P64`; take the next free ID at execution time. Tasks marked **ADR** need one.
- **Update the owning `CLAUDE.md`** in the same task whenever a file it names moves (root §10).
- **Verify against a baseline.** ~9 tests fail with `ConnectError` whenever the stack is down, and a
  single-worker Playwright run times out on live-model turns. Before blaming a change: rerun, then
  `git stash`, rerun, and diff the two `FAILED` lists. Report the diff, never the raw count.
- **Per-task check set:** `make lint`, `make test-contract`, `make eval-fast`, `make gen-check`, plus
  the suites the task names. `make typecheck-ui` and `make ui-test` for any UI task.
- **Commit steps apply only if the user has asked for commits**; otherwise leave the work unstaged
  and report. Never push.
- **No new runtime dependency** without an ADR. Dev-only additions are called out per task.

## Review focus

Failure modes this refactor invites that the existing suites would not catch. Each is pinned by a
test in the task that owns the code.

1. **Config read at import instead of at construction.** Tests mutate `os.environ` mid-process
   (`CHENNAI_FAULTS`, `ATLATICA_GRAPH_DB`, `CHAT_MEMORY_DB`). A settings object cached at import
   returns the old value. Expected: a setting changed before app/client construction is honoured.
   → test in **T1.1**.
2. **Event-loop-bound objects moved onto long-lived state.** stdio MCP sessions, locks and
   semaphores bind to the loop that created them; the suite creates one loop per test (P45, P47).
   Expected: a client built in one loop still works in the next. → test in **T4.5**.
3. **stdio transport silently diverging from HTTP.** Most deterministic tests drive HTTP; the
   running stack uses stdio. Expected: identical `ToolInvocation` for the same call on both.
   → parity test in **T4.5**.
4. **Ledger and ordering lost in the generic tool loop.** A call with unparseable JSON arguments, a
   call to an unknown tool, and an iteration budget that runs out must each still produce exactly one
   ledger record, in call order (P41, P58). → tests in **T4.3**.
5. **Cancellation swallowed by a new wrapper.** A client Stop must propagate as `CancelledError`
   through the LLM wrapper, the tool loop and the fan-out, never becoming a fake limitation or
   verdict (P45). → test in **T4.2**.

---

## 1. How the standards map onto this repo

Four of the standards cannot be applied literally. This is how each is interpreted here.

| Standard as written | Constraint in this repo | Interpretation used in this plan |
|---|---|---|
| "Single config module" (§1) | The Lego rule forbids one component importing another's settings; `platform` is the only shared code. Bash and TypeScript cannot import Python. | One Python reader: `chennai_platform/shared/settings.py` (beside the existing `config.py` for LLM secrets). One committed data file for process endpoints: `config/services.toml` (precedent: `config/models.toml`, P61). Bash reads it through a platform CLI; the UI gets a generated `endpoints.generated.ts` from `make gen`. |
| "LangChain 1.x `context_schema` / `ToolRuntime`" (§5) | No agent framework is used. Migrating to one was assessed and **rejected** in P47 (handoffs cannot carry per-claim provenance; it would replace the code-side merge). | Apply the principle, not the library: one typed, frozen `RunContext` passed as a single argument instead of 9–16 positional parameters, module globals and closures. |
| "All tools live in one `tools.py`" (§4) | Tools exist in two components that must not import each other: the gateway's data tools and the agent layer's synthetic tools. | One tools module **per component**. `gateway_app/registry.py` already is that for the gateway. The agent layer gets `agents/_runtime/tools.py`; orchestrator-only knowledge tools stay in `agents/orchestrator/knowledge_tools.py` because specialists must not hold them (agents/CLAUDE.md rule 2). |
| "Exactly one way to call any external system" (§2) | Two gateway transports are a recorded decision (P24): stdio for the running stack, HTTP for deterministic tests. | Two transports, **one client interface, one factory, one instance per process**. What is removed is the eight independent `make_gateway_client()` call sites, not the second transport. |

Two further decisions bound what "use the framework's idioms" may mean:
- **Pooled HTTP clients stay deferred** (P45): a cached `httpx.AsyncClient` binds to one loop and
  raised a real cross-loop `RuntimeError`. This plan centralises *how* a client is built, not its lifetime.
- **The agent layer stays async with sequential tool calls inside one agent** (P45): `results.py`
  builds trend claims by index across `guard.get_all(tool)`, so `record_success` order is load-bearing.

---

## 2. Findings

Severity: **H** blocks a checklist item outright · **M** real drift or maintenance risk · **L** tidy-up.
Line numbers are at commit `f944fd9`.

### Standard 1 — Configuration and constants

| ID | Sev | Finding | Evidence |
|---|---|---|---|
| R-01 | H | Process endpoints and ports are defined in 14 places. | `data/canonical/build.py:220-225` (the canonical owner per data/CLAUDE.md); `mcp/shared-gateway/gateway_app/settings.py:7-15`; `agents/_runtime/gateway.py:29`; `agents/_runtime/retrieval_client.py:17`; `knowledge/atlatica/ingestion/ingest.py:32` (a second `ATLAS_BASE_URL`); `interfaces/api/api_app/main.py:329` (CORS origins); `scripts/dev_up.sh:56-86`; `scripts/dev_down.sh:19`; `scripts/live_smoke.py:25`; `scripts/eval_live.py:43`; `interfaces/analyst-ui/src/api.ts:4`; `vite.config.ts:7`; `playwright.config.ts:10`; `const UI = …` in 8 `e2e/*.spec.ts` files. |
| R-02 | H | Environment variables are read in 14 modules, most at import time. | `os.environ` in `agents/_runtime/gateway.py:29,330`, `retrieval_client.py:17`, `evaluator/evaluator.py:48`, `orchestrator/orchestrator.py:80-81`, `knowledge/atlatica/graph_store.py:26`, `ingestion/ingest.py:32`, `gateway_app/settings.py`, `gateway_app/stdio_server.py:49,80`, `memory/store.py:51`, `shared/llm.py:23`, six `services/*/settings.py`. `tests/integration/test_atlatica.py:72,228,275` needs `importlib.reload` to re-read one. |
| R-03 | M | Timeouts are unnamed literals scattered across clients. | `gateway.py:53` (15.0), `:141` (30.0); `retrieval_client.py:20` (5.0); `ingest.py:46` (10.0); `live_smoke.py` (3, 120). |
| R-04 | H | Utilization thresholds (85 / 100) are defined in code once and restated as literals four more times. | Owner: `agents/nse-stress/agent.py:30-31`. Copies: `interfaces/api/api_app/main.py:170-172`; `agents/_runtime/loop.py:162-164` (narration prompt); `agents/nse-stress/agent.py:80` (prompt); UI prose in `components/grounding.ts:170,179`, `architecture.ts:55`. |
| R-05 | H | The specialist roster is hand-listed in 9 places across 4 components. | `agents/load.py:13-20`; `orchestrator.py:84-98` (`_ROUTES`), `:100` (`_ALL_AGENTS`), `:118-125` (`_AGENT_PURPOSE`); `interfaces/api/api_app/main.py:250`; `scripts/gen_artifacts.py:59`; `gateway_app/registry.py:448-456`; UI `src/types.ts:96-104`, `components/ModelPane.tsx:6-14`. |
| R-06 | M | Source-system display labels are duplicated, twice in one file. | `orchestrator.py:101-104` and `:173-176` are the same dict; canonical display names already live in `data/canonical/build.py:220-225`; `agents/nse-stress/agent.py:129` hard-codes "MadRisk Credit". |
| R-07 | M | Tool names are string literals repeated across modules. | `FX_TOOL` in 4 specialists; `ISSUES_TOOL`, `DESK_RWA_TOOL`, `LIST_DOCS_TOOL`, `GET_DOC_TOOL` in 2 each; `"lineage.get_metadata"` in 6 `build_spec()`s; `"credit_risk.get_nse"`/`"limits.get_status"` in `orchestrator.py:434,438`; `"resolve_counterparty"`/`"calculate"` in `loop.py`, `ledger.py:22`, `results.py:157`, `evaluator/checks.py:24`; `"atlatica.*"` in `orchestrator.py` and `knowledge_tools.py:24-29`. |
| R-08 | M | The error envelope is hand-built as a dict literal in 5 places, and error codes are bare strings although `ErrorCode` exists. | Envelope: `api_app/main.py:280,348`; `gateway_app/invoke.py:104`; `shared/service.py:47`; `madrisk_app/main.py:53`. Codes: `"UPSTREAM_UNAVAILABLE"`, `"VALIDATION_ERROR"`, `"MALFORMED_UPSTREAM"` in `agents/_runtime/gateway.py`; agent-only codes `ENTITY_NOT_FOUND`, `ENTITY_AMBIGUOUS`, `CALC_ERROR`, `UNKNOWN_TOOL`, `RETRIEVAL_NO_RESULT` have no enum at all. |
| R-09 | L | ISO-date regex ×3 and the epoch sentinel `"1970-01-01"` ×7. | `_ISO_DATE_RE` in `limmon_app/main.py:22`, `madrisk_app/main.py:37`, `stress_app/main.py:23`; sentinel in `limmon_app/main.py:91,116`, `madrisk_app/main.py:290`, `marina_app/main.py:37`, `stress_app/main.py:32`, `atlas_app/db.py:37`, `work_app/db.py:38` (see BUG-8). |
| R-10 | M | LLM call parameters and loop limits are repeated literals. | `temperature=0` + `**model_call_kwargs(model)` at 9 call sites; `"Now write the final answer for the user."` at `loop.py:432` and `orchestrator.py:571`; history windows `[-4:]`, `[-6:]`, `[-4:]`; truncations `2000`, `1000`, `200`; `_CALC_ITERS`, `_ENRICH_ITERS`, `max_iters`. |
| R-11 | L | Dead constants. | `PORT` and `DISPLAY_NAME` in all six `services/*/settings.py` and `PORT` in `gateway_app/settings.py` are referenced nowhere. |
| R-12 | L | UI storage keys and a magic title are spread over three files. | `App.tsx:31` (`STORAGE_KEY`), `Root.tsx` (`THEME_KEY`), `session.ts:17`; `"New conversation"` is both the default title (`App.tsx:42`) and the auto-title sentinel (`:178`). |
| R-13 | M | Dependencies are floors, not pins, and nothing records what was tested. | `platform/pyproject.toml:10-20` says `openai>=1.30`, `mcp>=1.2`; the venv runs `openai 2.48.0`, `mcp 1.28.1`. No lock or constraints file exists. |

### Standard 2 — One way to do each thing

| ID | Sev | Finding | Evidence |
|---|---|---|---|
| R-14 | H | `chat.completions.create` is called directly at 9 sites in 4 modules; the per-model kwargs rule is a convention each site must remember. | `loop.py:396,430,471`; `orchestrator.py:151,250,531,569`; `evaluator/evaluator.py:185`; `api_app/main.py:118`. `shared/llm.py:26` documents "applied at every call site". |
| R-15 | H | `make_gateway_client()` is called from 9 places, each building its own client. | Six specialist `answer()` defaults; `orchestrator.py:814`; `api_app/main.py:73`; `api_app/main.py:388` (one per `/ready` probe — see BUG-2). |
| R-16 | M | HTTP plumbing is re-implemented per caller. | Four modules open their own `httpx` client (`gateway.py:59,73`, `retrieval_client.py:27`, `invoke.py:88`, `ingest.py:48`); `_safe_json` is defined twice (`gateway.py:102`, `invoke.py:130`); two scripts call the API with raw `httpx` and their own base URL. |
| R-17 | H | The FastAPI scaffold exists four times. | `install_common` (`shared/service.py`) vs hand-written correlation middleware + error handler + health in `api_app/main.py:335-355`, `gateway_app/main.py:44-61`, `knowledge/atlatica/retrieval/main.py:76-99`, and `madrisk_app/main.py:43-95` (P19 left madrisk inline). madrisk also has private `_envelope_kwargs` and `_validate_date`. |
| R-18 | M | Two ways to put the repo on the import path. | The Makefile sets `PYTHONPATH`; `sys.path.insert` preludes also exist in `api_app/main.py:22-25`, `retrieval/main.py:12-14`, 4 scripts and 34 test modules (39 inserts), each forcing `# noqa: E402` on every import below it. |
| R-19 | M | Two ways to assemble a specialist result. | Five specialists use `build_standard_result`; `agents/nse-stress/agent.py:109-193` hand-rolls an 85-line equivalent with six branch combinations, and has already diverged (BUG-5). |
| R-20 | M | Connection handling is copy-pasted in every route. | `conn = db.connect(); try: … finally: conn.close()` appears 37 times across the six `services/*/main.py`; `connect`/`db_ready` are near-identical in six `db.py`; the "unlink, mkdir, connect, executescript" preamble is in six `seed_loader.py`. |
| R-21 | L | Playwright helpers are duplicated per spec. | `ask` ×5, `seriousOrCritical` ×3, `fmt` ×2, `const UI` ×8 — while `playwright.config.ts` already sets `baseURL` and `e2e/fixtures.ts` exists. |

### Standard 3 — Module organisation and dependencies

| ID | Sev | Finding | Evidence |
|---|---|---|---|
| R-22 | H | A circular import, hidden behind a function-level import. | `orchestrator.py:56` imports `agents.evaluator`; `agents/evaluator/roster.py:21-22` imports `agents.orchestrator.orchestrator._AGENT_PURPOSE` lazily. |
| R-23 | H | The API entry point holds business logic and is imported by other modules. | `interfaces/api/api_app/main.py` (559 lines): LLM fact extraction (`:113`), entity linking (`:144`), severity classification (`:155`), data-quality ranking (`:177`), response mapping (`:184`), model validation (`:257`), memory orchestration inside a 234-line `create_app`. Tests import `_STATE`, `app`, `_severity_from_claims` and patch `api_main.run_orchestrator`. |
| R-24 | M | Private names cross module and component boundaries. | `roster.py:22` (`_AGENT_PURPOSE`); `api_app/main.py:57-58` reaches into the underscore-private `agents._runtime` package and its `retrieval_client` submodule; specialists import `agents._runtime.gateway` / `.loop` past the package `__init__`; tests patch `orch._synthesize`, `_enrich_single`, `_merge`, `_orchestrate`, `_ROUTES`, `loop._narrate`, `config._ENV_PATH`, `config._MODELS`. |
| R-25 | H | `orchestrator.py` (939 lines) has eight responsibilities. | Keyword routing, LLM router, conversational reply + capability manifest, lineage path, ambiguity detection, conflict detection, synthesis/enrichment, fan-out — plus five prompts. |
| R-26 | M | Other modules that cannot be described in one sentence. | `agents/_runtime/loop.py` (calculator, row extraction, schema conversion, tool execution, narration, the run loop, a default persona prompt); `gateway.py` (two transports, a DTO, a factory); `results.py` (generic assembly **and** LimMon rollup, FX claims, Confluence document claims). |
| R-27 | M | Specialist directories are not importable, so a hand-rolled loader exists. | Hyphenated dirs (`agents/nse-stress/`) force `agents/load.py`: `importlib.util.spec_from_file_location`, a module cache, a lock, and `preload_all()`. |
| R-28 | L | Retrieval reaches into its sibling CLI module for an embedder. | `knowledge/atlatica/retrieval/main.py:70-72` imports `default_embedder` from `ingestion/ingest.py`. |

### Standard 4 — Infrastructure vs business logic

| ID | Sev | Finding | Evidence |
|---|---|---|---|
| R-29 | H | The generic harness hard-codes credit-risk domain detail. | `loop.py:145-168` — the default `narration_system` (persona, `$B` formatting, utilization bands, `nse_usd` examples); `:111-123` — the calculator description names `entity_type, nse_usd, limit_usd, utilization_pct`; `:177-192` and `:296-332` — counterparty resolution; `:68` — `_ROW_LIST_KEYS`; `:171` — a CCR capability message; `:375-380` — the entity-resolution paragraph. |
| R-30 | H | Three hand-rolled tool loops re-implement the same machinery. | `loop.py:470-493` (data tools), `loop.py:395-435` (calculator), `orchestrator.py:526-574` (enrichment). Each repeats create → append assistant → `json.loads` with a `JSONDecodeError → {}` fallback → dispatch → append tool message → "exhausted" follow-up. `_assistant_msg_to_dict` is defined twice, verbatim (`loop.py:271`, `orchestrator.py:502`). |
| R-31 | H | Functions too long or too wide to summarise in one line. | `_orchestrate` 140 lines / 12 params / 5 return points; `run_orchestrator` 16 params; `run_agent` 93 / 10; `_narrate` 87 / 9; `_execute_tool_call` 9 params; `_lineage_context_reply` 85; nse `_build_result` 85; capital-rwa `_build_claims` 88; `evaluate_grounding` 77 / 9; `code_checks` 85; `execute_tool` 79; API `create_app` 234; `ingest.transform` 87; `live_smoke.main` 153. Service `create_app`s run 76–256 lines of nested route closures. |
| R-32 | M | Agent-layer tools are scattered. | Descriptors and handlers in `loop.py` (`_CALCULATOR_TOOL`, `_calculate`, `_RESOLVE_TOOL`); name sets in `ledger.py:22` and `evaluator/checks.py:24`; knowledge tools in `orchestrator/knowledge_tools.py`. |
| R-33 | M | Six specialists carry identical boilerplate. | The same 9-parameter `answer()` wrapper and a one-line `_build_result` wrapper in every `agent.py`; five of them untyped. `AgentSpec` lacks the fields (`data_tools`, `claim_builder`, `nudge`, `source_display`) that would make both disappear. |

### Standard 5 — Framework idioms

| ID | Sev | Finding | Evidence |
|---|---|---|---|
| R-34 | H | Module-level mutable state stands in for framework state. | `api_app/main.py:67` (`_STATE` dict, lazily filled; FastAPI provides `app.state` + lifespan + `Depends`); `orchestrator.py:171` (`_MANIFEST_CACHE`, never invalidated — BUG-3); `agents/load.py:25`; `stdio_server.py:49` (`AGENT`); `shared/config.py:44,49` (`_MODELS`, `ALLOWED_MODELS` computed at import). |
| R-35 | H | Run-scoped state travels as long positional parameter lists. | `question, history, llm, model, correlation_id, gateway, resolver, guard, memory_context` is threaded through `run_orchestrator` → `_orchestrate` → `answer` → `run_agent` → `_execute_tool_call` / `_narrate`; five specialists call `run_agent` positionally. |
| R-36 | M | Loose dicts and tuples cross module boundaries. | `ResultBuilder` returns a 4-tuple; `llm_route` returns `dict`; `resolutions: dict[str, dict]`; `hierarchy_status_rollup` returns a dict; `list_tools` returns `list[dict]`; `RetrievalClient` returns `Optional[dict]` although `chennai_platform.contracts.retrieval` defines the typed responses; knowledge-tool results are dicts keyed on `"available"`; `evaluator_roster: dict`; `history: list[dict]`; `llm: Any` everywhere; `ChatProgressEvent.stage` is `str` while the stage vocabulary is literal strings in the orchestrator, the API and `src/progress.ts`. |
| R-37 | M | Hand-rolled validation where FastAPI/Pydantic provide it — and the framework path is not wired to the platform error shape. | `_ISO_DATE_RE` checks and `_SEVERITIES` sets instead of typed query params; three LLM JSON replies parsed with `json.loads` + manual key checks (`orchestrator.py:155-165`, `api_app/main.py:130-141`, `evaluator.py:195-196`) instead of a Pydantic model. `install_common` registers no `RequestValidationError` handler (BUG-1). |
| R-38 | M | The stdio MCP error channel is a string protocol. | `stdio_server.py:89-91` raises `RuntimeError(json.dumps(...))`; the client recovers it by finding the first `{` (`gateway.py:312-325`) and classifies validation failures by the substring `"validation error"` (`:298`). |

### Standard 6 — Agent design

| ID | Sev | Finding | Evidence |
|---|---|---|---|
| R-39 | M | Specialist prompts re-describe every tool and script tool choice. | Each `SYSTEM_PROMPT` has a "WHAT YOU CAN DO" block restating tool descriptions that already carry "Use for / Do NOT use for" in `registry.py` (drift risk), and a "HOW TO RESPOND" block of ordered steps ("call resolve_counterparty first", "Call this ONCE", LimMon's "TOOL CHOICE" paragraph at `limmon/agent.py:57-60`). nse-stress is 3.3k characters. Three prompts still say "the system appends the exact figures" (BUG-10). |
| R-40 | M | Orchestrator prompts duplicate each other and their tools. | `_SYNTHESIS_SYSTEM` (`orchestrator.py:474`) and `_ENRICH_SINGLE_SYSTEM` (`:614`) share the grounding rule and the data-quality-anomaly paragraph verbatim; that paragraph also restates the `atlatica_data_quality_anomalies` tool description (`knowledge_tools.py:93-100`). |
| R-41 | M | Deterministic work is left to the model. | Entity resolution is an instruction ("call resolve_counterparty first") although the API already links entities in code (`api_app/main.py:144`) and `agents/CLAUDE.md` says the orchestrator passes canonical IDs to specialists — the code passes only the question (`orchestrator.py:884-889`). Utilization bands are restated in the narration prompt instead of being handed over as a code-computed `flag` per row (root rule 11, P46). |

---

## 3. Checked and clean

Evidence for the "checked across all components" checklist item. These need no task.

- **UI → API only.** All four `fetch` calls are in `interfaces/analyst-ui/src/api.ts`; no component
  module calls the network. Demo credentials and the session key are single-sourced in `session.ts`.
- **One LLM client factory.** Every OpenAI client is built in `shared/llm.py` (three factories); no
  provider endpoint or key appears in source.
- **Gateway internals.** One registry dict and one execution core (`invoke.py`) serve both
  transports; names are regex-asserted at import. The descriptions follow the "Use for / Do NOT" standard.
- **Contracts.** One package; services return contract models; the gateway validates every upstream
  response against them.
- **Services.** No agent, MCP or LLM import in any simulator; each opens only its own SQLite.
- **Memory.** A pure store; extraction and linking are passed in (P16).
- **Evaluator.** Falsifiable checks are code (`checks.py`); the model answers one question; a prompt
  budget (`MAX_PROMPT_CHARS`) is asserted in tests.
- **Generated artifacts.** `scripts/gen_artifacts.py` plus a staleness contract test already exist —
  this plan extends that mechanism rather than inventing another.
- **UI styling.** Colours are tokenised: 317 `var(--…)` uses, 3 raw hex values outside the token
  block in `styles.css`, none in `.tsx`.
- **Secrets.** `Config.__repr__` redacts; errors name the variable, never the value.

---

## 4. Defects found in passing

Not refactors. Each is fixed by the task named, with a test written first. "Verified" means
reproduced; "by inspection" means read from the code and still to be confirmed by that test.

| ID | Defect | Status | Fixed in |
|---|---|---|---|
| BUG-1 | Simulator validation errors bypass the canonical error envelope. `GET /api/v1/breaches?limit=99999` on limmon returns `422 {"detail":[…]}` instead of `{"error":{"code":"VALIDATION_ERROR",…}}` (platform/CLAUDE.md error shape). `install_common` has no `RequestValidationError` handler. | Verified with `TestClient` | T2.1 |
| BUG-2 | `GET /ready` on the API builds a new gateway client per probe (`api_app/main.py:388`). Under `GATEWAY_TRANSPORT=stdio` each probe spawns an MCP server subprocess that is never closed. | By inspection | T6.1 |
| BUG-3 | `_capability_manifest` caches whatever it built first. If the gateway is unreachable on the first conversational turn, the tool-less manifest is served until restart (`orchestrator.py:193-216`). | By inspection | T5.2 |
| BUG-4 | `memory/store.py:51` — `CHAT_MEMORY_DB` overrides an explicit `db_path` argument (precedence inverted). | By inspection | T1.3 |
| BUG-5 | A failed tool is attributed to the agent's one fixed source label whatever system it belongs to. nse-stress always says "(source: MadRisk Credit)", even for `stress.*`, `marina.get_fx_rates` or `resolve_counterparty` (`agents/nse-stress/agent.py:127-131`), and lacks the resolution-specific wording P53 added to `build_standard_result`; limmon says "LimMon" for a failed `marina.get_fx_rates`, gsst-hvar says "Marina Data" for a failed `stress.get_scenario`. | By inspection | T4.6 |
| BUG-6 | `_lineage_context_reply` appends a fixed sentence about "FX Conversion" and the "FX Rates Feed" to the lineage claim whatever the retrieved chain contains (`orchestrator.py:363-365`) — an ungrounded assertion (root rule 3). It also hard-codes the canonical ID `ATTR-NSE` (`:338`), as does `ingest.py:288-291`, against data/CLAUDE.md. | By inspection | T5.3 |
| BUG-7 | `ChatResponse.as_of_date` is `claims[0].as_of_date` (`api_app/main.py:197`). On a trend turn that is the first date fetched, while `severity` is computed from the latest date. | By inspection | T6.2 |
| BUG-8 | Seven routes return `as_of_date="1970-01-01"` when the database has no anchor, instead of an error ("never fabricate a zero", services/CLAUDE.md). | By inspection | T2.3 |
| BUG-9 | `shared/config.py:51` falls back to a literal model name when `config/models.toml` lists none, contradicting root §4 / P61. | Verified by reading | T1.2 |
| BUG-10 | Stale text: "the system appends the exact figures" in the nse-stress, limmon and gsst-hvar prompts (narration has been model-written since P11/P43); `agent_running:<name>` in the orchestrator docstring (`:18`); `agents/CLAUDE.md` claims canonical IDs are passed to specialists. | Verified by reading | T8.1, T5.1 |
| BUG-11 | F5 conflict detection parses claim prose with regexes (`orchestrator.py:434-444`) and matches entities by display-name substring (`:457`). Rewording a claim silently disables it. | By inspection | T7.1 |
| BUG-12 | Fail-soft paths that swallow without logging: `llm_route` (`orchestrator.py:166`), the enrichment loop (`:575`), fact extraction (`api_app/main.py:131`), `default_embedder` (`ingest.py:71`), three probes in `/ready`. A silently degraded route or a lexical-only graph is invisible in logs. | Verified by reading | T4.2 (LLM calls), T2.5 (embedder), T6.1 (`/ready`) |

---

## 5. Target structure

Only files that are created, split, or change responsibility are listed.

```
config/
  services.toml                  NEW  every process: name, port, app_dir, uvicorn target, health path
constraints.txt                  NEW  the tested dependency versions
pytest.ini                       NEW  pythonpath (replaces 39 sys.path preludes)

platform/chennai_platform/shared/
  settings.py                    NEW  the one env reader for non-LLM settings; typed, built on demand
  config.py                           LLM config only; no import-time ALLOWED_MODELS
  llm.py                              + chat_complete(): the one chat-completions call site
  http.py                        NEW  httpx client construction, safe_json, error-envelope parsing
  service.py                          install_common for ALL nine FastAPI apps; validation handler

agents/
  roster.py                      NEW  AgentInfo per specialist: name, label, purpose, keywords, module
  public.py                      NEW  the only surface interfaces/api imports
  domain/                        NEW  credit-risk specifics, outside the harness
    thresholds.py                     utilization bands, utilization_flag(), severity_for()
    labels.py                         source-system labels (today's exact strings)
    tool_names.py                     gateway + synthetic + atlatica tool-name constants
    claims.py                         fx / document / money / limit-rollup claim builders
    persona.py                        narration prompt, capability message, calculator field hints
  _runtime/
    context.py                   NEW  RunContext, TurnRequest
    harness.py                   WAS loop.py — run_agent only, top to bottom
    tool_loop.py                 NEW  the one bounded tool loop
    tools.py                     NEW  synthetic tools: calculate, resolve; schema conversion
    narration.py                 NEW  narrate()
    gateway/                     WAS gateway.py
      types.py, http.py, stdio.py, __init__.py (make_gateway_client)
    results.py                        generic result assembly only
  nse_stress/ limmon/ jira/ capital_rwa/ gsst_hvar/ release_notes/     dirs renamed (importable)
  orchestrator/
    orchestrator.py                   the turn pipeline only
    routing.py conversation.py lineage.py entities.py
    fanout.py synthesis.py conflicts.py prompts.py                     NEW (split out)

interfaces/api/api_app/
  main.py                             create_app(): wiring only
  deps.py                        NEW  AppState on app.state, lifespan, dependencies
  routes/{chat,conversations,meta}.py NEW  APIRouters
  chat_service.py                NEW  one turn: memory → agents → response
  response.py                    NEW  AgentResult → ChatResponse (pure)
  memory_facts.py                NEW  fact extraction + entity linking

interfaces/analyst-ui/src/
  storage.ts                     NEW  keys + safe get/set
  hooks/useConversations.ts      NEW  conversation state, persistence, CRUD
  hooks/useChatStream.ts         NEW  submit / stop / progress
  components/{Composer,MessageList}.tsx  NEW
  endpoints.generated.ts         NEW  generated by make gen
  roster.generated.ts            NEW  generated by make gen

tests/structure/                 NEW  the guard suite (Phase 0)
```

Dependency direction after the refactor, enforced by `tests/structure/test_layering.py`:

```
entry points   api_app.main · gateway_app.main/stdio_server · services/*/main · scripts/*
     ↓
orchestration  agents.orchestrator.*  ·  api_app.chat_service
     ↓
domain         agents.<specialist>.agent · agents.domain.* · agents.evaluator.*
     ↓
harness        agents._runtime.*
     ↓
platform       chennai_platform.{shared,contracts,observability,security}
```

---

## 6. Tasks

Every task: write the failing test → see it fail → implement → run the per-task check set (Global
constraints) plus the suites named → update the named `CLAUDE.md` → (commit only if asked).
"**Breaks:**" lists test patch targets or imports that must be updated in the same task.

### Phase 0 — Baseline and structural guards

#### T0.1 Capture the baseline
**Files:** create `docs/refactor-baseline.md` (frozen record; add its row to `docs/CLAUDE.md`).
- [x] `make dev-up`, then record pass/fail lists for: `make test`, `make ui-test`, `make typecheck-ui`,
      `make lint`, `make gen-check`, `cd interfaces/analyst-ui && npx playwright test` (default workers).
- [x] `make dev-down`, rerun `make test`, and record the stack-down `FAILED` list separately.
- [x] Record `git rev-parse HEAD`, `python --version`, and the model named by `GET /api/v1/models`.
- [x] Every later phase ends by diffing against this file.

#### T0.2 Pin what was tested (R-13) — **ADR**
**Files:** create `constraints.txt`; modify `Makefile` (`setup`).
- [x] `./.venv/bin/pip freeze --exclude-editable > constraints.txt`.
- [x] `setup` becomes `$(PIP) install --quiet -c constraints.txt -e './platform[dev]'`.
- [x] Raise the floors in `platform/pyproject.toml` to the major versions actually in use
      (`openai>=2`, `mcp>=1.28`, `fastapi>=0.140`) so code is not written against an older API.
- [x] Test: `tests/structure/test_pins.py::test_every_runtime_dependency_is_constrained` — every
      name in `[project].dependencies` appears in `constraints.txt`.

#### T0.3 One import path (R-18)
**Files:** create `pytest.ini`; modify 34 test modules, `api_app/main.py:17-25`,
`knowledge/atlatica/retrieval/main.py:9-14`, `scripts/{eval_live,live_smoke,live_model_check}.py`, `ruff.toml`.
- [x] `pytest.ini`: `[pytest] pythonpath = . mcp/shared-gateway interfaces/api tests/evaluation
      services/madrisk-credit services/stress-analyzer services/limmon services/marina
      services/atlas-lineage services/work-management` (package names are unique — P5).
- [x] Delete every `sys.path.insert` prelude in `tests/` and the `# noqa: E402` markers it forced.
- [x] Delete the preludes in the two app modules; `scripts/dev_up.sh` already exports `PYTHONPATH`.
- [x] Scripts keep working through their `make` targets, which set `PYTHONPATH`; delete their
      preludes. `scripts/eval_live.py:31` also inserts `tests/evaluation`, which no target covers:
      change `eval-live` to `PYTHONPATH=$(CURDIR):$(CURDIR)/tests/evaluation`.
- [x] Test: `tests/structure/test_imports.py::test_no_sys_path_mutation` — AST scan: no call to
      `sys.path.insert/append` outside `scripts/gen_artifacts.py` (its `_import_from` is a scoped,
      restored insertion; allowlisted by name).
- [x] Run `make test` and `make dev-up && curl -sf localhost:8400/health`.

#### T0.4 The guard suite (enables Appendix A §7–§8) — **ADR**
**Files:** create `tests/structure/{__init__,_scan,test_config_literals,test_layering,test_single_client,test_roster,test_function_size,test_prompts}.py`;
create `tests/structure/allowlist.toml`; modify `Makefile` (`test-structure`, and add it to the
`eval_hook.sh` Stop hook), `tests/CLAUDE.md` (taxonomy row), root `CLAUDE.md` §5 (one line).

**Interfaces — produces** (`tests/structure/_scan.py`):
- `python_sources(include_tests: bool = False) -> list[Path]` — `git ls-files '*.py'`, minus `data/seeds/_out`.
- `imports_of(path: Path) -> set[str]` — absolute module names imported, via `ast`.
- `allowlisted(rule: str) -> set[str]` — entries from `allowlist.toml`; each entry is
  `{path, reason, remove_by}` where `remove_by` names the task that deletes it.

The guards. Each is written to **fail on today's tree**, then the current offenders are entered in
`allowlist.toml` so the suite goes green; every later task removes its own entries. A guard may never
gain an entry after T0.4 without an ADR.

| Test | Asserts | Offenders today |
|---|---|---|
| `test_no_host_literals` | No `localhost`, `127.0.0.1`, or `:(81\d\d\|8[234]00\|5173)` in any `.py`/`.ts`/`.tsx`/`.sh` outside `config/`, `settings.py`, `*.generated.ts`, docs-as-data files (`architecture.ts`, `techstack.ts`, `grounding.ts`). | R-01 (14) |
| `test_env_read_only_in_settings` | `os.environ` / `os.getenv` only in `shared/settings.py`, `shared/config.py`, `contracts/faults.py`, and the stdio child-env passthrough. | R-02 (14) |
| `test_single_llm_call_site` | `.chat.completions.create` only in `shared/llm.py` and `scripts/live_model_check.py`. | R-14 (9) |
| `test_single_gateway_factory_call` | `make_gateway_client(` is called only in `agents/public.py`. | R-15 (9) |
| `test_httpx_only_in_clients` | `import httpx` only in `shared/http.py`, the two gateway transports, `retrieval_client.py`, `gateway_app/invoke.py`, `ingest.py`, `scripts/_api.py`. | R-16 |
| `test_layering` | No module imports from a higher layer of §5's diagram; nothing imports `api_app.main`, `gateway_app.main`, or any `services/*/main`; no cycle among first-party modules (function-level imports included). | R-22, R-23 |
| `test_no_private_cross_imports` | No `from x import _name` across modules; nothing outside `agents/` imports `agents._runtime`. | R-24 |
| `test_roster_single_source` | The six specialist names appear as a literal collection only in `agents/roster.py`; `AGENT_SCOPES` keys == roster names + `orchestrator`. | R-05 |
| `test_function_size` | No function over 60 lines or 6 parameters (`self` excluded). Exempt: `data/seeds/`, and FastAPI route handlers (functions decorated by an app or router method), whose parameters are the query surface. `create_app` is exempt only until T2.3 / T6.1. | R-31 (17 long / 17 wide) |
| `test_prompt_budget` | Every module-level prompt constant is ≤ 1 500 characters; no two prompts share a sentence of more than 80 characters. Seven prompts exceed it today (nse-stress 3 339, limmon 2 143, evaluator 1 969, synthesis 1 954, capital-rwa 1 920, narration 1 831, enrich-single 1 724) and stay allowlisted until Phase 8. | R-39, R-40 |
| `test_no_duplicate_helpers` | No top-level function defined with an identical body in two modules. | R-30, R-16 |

- [x] Also enable ruff rules `PLR0913` (max-args 6), `PLR0915`, `C901` (max-complexity 12), `TID251`
      (ban `os.environ` with per-file exemptions), `SLF001`, and `PLC0415` (import outside top level),
      with per-file ignores mirroring `allowlist.toml`.
- [x] `make test-structure` (new target) runs `pytest tests/structure -q`. Add it to
      `scripts/eval_hook.sh`, and widen that hook's path filter — today it fires only for changes
      under `agents`, `mcp` and `platform/contracts` — to every tracked source directory for this target.

#### T0.5 Snapshot every prompt and code-rendered text before moving anything
**Files:** create `tests/integration/test_prompt_snapshots.py`, `tests/integration/snapshots/*.txt`.

Moves in Phases 1–6 re-derive strings from new sources (labels, roster order, thresholds). A snapshot
is the only thing that notices a one-character drift in a prompt.
- [x] Capture, from the tree at `f944fd9`, one text file each for: the system prompt every specialist
      sends (including the `REPORTING DATES` suffix); `AgentSpec.narration_system`; the calculator and
      resolve tool descriptors; `_ROUTER_SYSTEM`; `_CONVERSATION_SYSTEM` formatted with a fixed fake
      tool list (this pins `_capability_manifest`'s rendering and label order); `_SYNTHESIS_SYSTEM`;
      `_ENRICH_SINGLE_SYSTEM`; the synthesis fact block for a fixed two-agent result (pins source
      labels and grouping); the evaluator `_SYSTEM` and `roster.render()` output;
      `_sectioned_narrative` for the same fixed result; `material_findings_directive`.
- [x] `test_prompts_unchanged` compares byte-for-byte. Phases 1–6 must never regenerate these files;
      Phase 8 regenerates them deliberately, one task at a time.

### Phase 1 — Configuration and constants

#### T1.1 Typed settings, read on demand (R-01, R-02, R-03, R-11) — **ADR**
**Files:** create `config/services.toml`, `platform/chennai_platform/shared/settings.py`,
`tests/contract/test_settings.py`; modify `shared/__init__.py`, `gateway_app/settings.py`,
six `services/*/settings.py`, `agents/_runtime/{gateway,retrieval_client}.py`,
`agents/evaluator/evaluator.py`, `agents/orchestrator/orchestrator.py`, `knowledge/atlatica/{graph_store,ingestion/ingest}.py`,
`data/canonical/build.py`, `platform/CLAUDE.md`, `README.md` (ports table → link).

**Interfaces — produces:**
```python
@dataclass(frozen=True)
class ProcessSpec:
    name: str; port: int; app_dir: str; target: str
    kind: Literal["uvicorn", "npm"] = "uvicorn"
    host: str = "127.0.0.1"              # the UI entry is "localhost": Vite binds ::1 first on macOS
    health_path: str = "/health"
    @property
    def base_url(self) -> str            # f"http://{host}:{port}"

@dataclass(frozen=True)
class Timeouts: llm: float; specialist: float; evaluator: float; gateway_http: float
                gateway_stdio: float; gateway_upstream: float; retrieval: float; ingestion: float

@dataclass(frozen=True)
class Settings:
    processes: Mapping[str, ProcessSpec]     # keyed by name, from config/services.toml
    timeouts: Timeouts
    gateway_transport: Literal["http", "stdio"]
    max_concurrent_specialists: int
    chat_memory_db: Path; atlatica_graph_db: Path
    cors_origins: tuple[str, ...]            # derived from the ui process, both host spellings
    def url(self, name: str) -> str          # env override <NAME>_BASE_URL wins, else processes[name].base_url

def load_settings() -> Settings              # reads env + TOML on EVERY call; never cached at import
def service_db_path(service: str) -> Path    # <SERVICE>_DB_PATH override, else the service-local default
def service_seed_artifact(service: str) -> Path
```
- [x] Tests (`test_settings.py`): defaults equal today's literals (8101–8106, 8200, 8300, 8400, 5173;
      timeouts 60/90/20/15/30/10/5/10; concurrency 4); every existing env name still overrides
      (`GATEWAY_BASE_URL`, `RETRIEVAL_BASE_URL`, `MADRISK_BASE_URL` … `WORK_BASE_URL`,
      `GATEWAY_UPSTREAM_TIMEOUT`, `SPECIALIST_TIMEOUT_SECONDS`, `MAX_CONCURRENT_SPECIALISTS`,
      `EVALUATOR_TIMEOUT_SECONDS`, `LLM_TIMEOUT_SECONDS`, `GATEWAY_TRANSPORT`, `CHAT_MEMORY_DB`,
      `ATLATICA_GRAPH_DB`, `*_DB_PATH`, `*_SEED_ARTIFACT`).
- [x] **Review-focus 1:** `test_env_change_before_construction_is_honoured` — set
      `ATLATICA_GRAPH_DB`, call `load_settings()`, change it, call again; the second value wins.
- [x] Replace each module-level env read with a value passed in from the caller's `Settings`
      (constructor default `None` → `load_settings()` at construction). Keep the module constants
      `SPECIALIST_TIMEOUT_SECONDS`, `MAX_CONCURRENT_SPECIALISTS`, `EVALUATOR_TIMEOUT_SECONDS` only
      until T5.5 / T4.7, because tests patch them (**Breaks:** `test_orchestrator_parallel.py:139,169`,
      `test_evaluator.py:119` — repoint to the settings object in those tasks).
- [x] `data/canonical/build.py:220-225` reads ports from `load_settings().processes`; run
      `make seeds` and confirm `registry.json` is byte-identical.
- [x] Delete the unused `PORT` / `DISPLAY_NAME` constants (R-11).
- [x] Remove the `importlib.reload` workarounds in `tests/integration/test_atlatica.py`.

#### T1.2 LLM config without import-time state (R-34 part, BUG-9)
**Files:** modify `shared/config.py`, `shared/llm.py`, `shared/__init__.py`, `api_app/main.py`,
`tests/contract/test_platform.py`, `scripts/live_model_check.py`.

**Interfaces — produces:** `load_models_file() -> ModelsFile` (frozen dataclass: `default_model`,
`selectable: frozenset[str]`, `call_kwargs: Mapping[str, Mapping[str, object]]`, `evaluator_model`,
`evaluator_reasoning_effort`); `allowed_models() -> frozenset[str]`; `Config.timeout_seconds`.
- [x] Test: `test_empty_selectable_list_is_an_error_not_a_default` — with `[selectable].models = []`,
      `allowed_models()` raises `RuntimeError` naming `config/models.toml` (replaces the literal fallback).
- [x] `ALLOWED_MODELS` and `MODEL_CALL_KWARGS` become functions; `get_evaluator_client` reuses
      `_client_kwargs` instead of rebuilding it (`llm.py:103-109`).
- [x] **Breaks:** `monkeypatch.setattr("chennai_platform.shared.config._MODELS", {})`
      (`test_platform.py:66`) → patch `load_models_file`; every `ALLOWED_MODELS` import.

#### T1.3 Constants with one owner (R-04, R-06, R-07, R-08, R-09, R-10, BUG-4)
**Files:** create `agents/domain/{__init__,thresholds,tool_names,labels}.py`,
`platform/chennai_platform/contracts/agent_errors.py`; modify the six specialists, `orchestrator.py`,
`_runtime/{loop,ledger,results}.py`, `evaluator/checks.py`, `orchestrator/knowledge_tools.py`,
`api_app/main.py`, `memory/store.py`, `agents/CLAUDE.md`.

**Interfaces — produces:**
```python
# agents/domain/thresholds.py
WARNING_UTILIZATION_PCT: Final = 85.0
BREACH_UTILIZATION_PCT: Final = 100.0
UtilizationFlag = Literal["OK", "WARNING", "BREACH"]
def utilization_flag(pct: float) -> UtilizationFlag
def severity_for(pcts: Iterable[float]) -> UtilizationFlag | None     # worst flag; None when empty
def bands_sentence() -> str                                            # the one prose rendering, for prompts

# agents/domain/tool_names.py — one StrEnum per family
class GatewayTool(StrEnum): NSE = "credit_risk.get_nse"; …             # all 22, asserted == registry in a contract test
class RuntimeTool(StrEnum): RESOLVE = "resolve_counterparty"; CALCULATE = "calculate"
class KnowledgeTool(StrEnum): SEARCH = "atlatica.search"; CONCEPT = …; LINEAGE = …; VARIANCE = …; RESOLVE_ENTITY = …

# chennai_platform/contracts/agent_errors.py
class AgentErrorCode(StrEnum): ENTITY_NOT_FOUND; ENTITY_AMBIGUOUS; CALC_ERROR; UNKNOWN_TOOL; RETRIEVAL_NO_RESULT
```
- [x] Tests: `test_thresholds.py` — 85.0 → `OK`, 85.01 → `WARNING`, 100.0 → `WARNING`, 100.01 →
      `BREACH`; `severity_for([])` is `None`. Contract test: `set(GatewayTool) == set(registry.TOOLS)`.
- [x] `api_app/main.py:_severity_from_claims` calls `severity_for`; `nse-stress._flag_for` is deleted.
- [x] Source labels: one `SOURCE_LABELS: Mapping[str, str]` and `source_label(source_system_id) -> str`
      in `agents/domain/labels.py`, holding **today's exact strings** (`"Atlas/Lineage"`,
      `"JIRA/Confluence"`, …); delete both dicts in `orchestrator.py`. Do **not** derive them from
      the canonical registry here — its display names differ (`"Atlas / Lineage"`,
      `"JIRA / Confluence (Quill)"`) and would change prompts and narratives. Unifying the two is
      a text change and belongs to T8.2.
- [x] `DOMAIN_SOURCE: Mapping[str, str]` in `tool_names.py` maps a tool's namespace to its
      `source_system` (`credit_risk → madrisk-credit`, `limits → lms`, …), contract-tested against
      `registry.TOOLS`; `tool_source_label(tool) -> str` composes the two. Used by T4.6.
- [x] `memory/store.py`: `ConversationMemory(db_path: Path | None = None)` — an explicit argument
      wins; otherwise `load_settings().chat_memory_db`. Test: `test_explicit_db_path_beats_env`.
- [x] Name the loop limits and windows once, in the module that owns each loop (finished in T4.3).

#### T1.4 Endpoints for bash and the UI (R-01 remainder, R-05 UI half, R-21)
**Files:** modify `scripts/{dev_up,dev_down}.sh`, `scripts/gen_artifacts.py`,
`interfaces/analyst-ui/{vite.config.ts,playwright.config.ts,src/api.ts,src/types.ts,src/components/ModelPane.tsx}`,
`e2e/fixtures.ts`, eight `e2e/*.spec.ts`; create `scripts/_api.py`, `src/endpoints.generated.ts`,
`src/roster.generated.ts`, `e2e/helpers.ts`.
- [x] *(Done as `python -m chennai_platform.shared.settings_cli` — see P66 for why a separate module.)*
      `python -m chennai_platform.shared.settings --processes [--group NAME]` prints
      `name kind host port app_dir target health_path` per line. `config/services.toml` gives each
      process a `group` (`simulators`, `knowledge`, `gateway`, `api`, `ui`).
- [x] `dev_up.sh` keeps its sequence explicit — start + wait `simulators` → run Atlatica ingestion →
      start `knowledge` and `gateway` → `export GATEWAY_TRANSPORT=${GATEWAY_TRANSPORT:-stdio}` →
      start `api` → wait → start `ui` (`kind = npm`, probed on its own `host`). Only the per-process
      rows come from the CLI; the ordering and the two side steps stay in the script.
- [x] `dev_down.sh` reads its port list from the same CLI. No port literal remains in either script.
- [x] *(Finished in T3.1 / P68: `roster.generated.ts` is generated and wired.)* *(Half done: `endpoints.generated.ts` is generated and wired; `roster.generated.ts` is deferred to
      T3.1, whose `agents/roster.py` is its only non-duplicating source — P66.)*
      `make gen` writes `endpoints.generated.ts` (`API_BASE_DEFAULT`, `UI_PORT`, `UI_ORIGIN`) and
      `roster.generated.ts` (`MODEL_AGENTS`, `AGENT_LABELS`) — the latter is wired in T3.1.
      Both are covered by the existing staleness test.
- [x] `api.ts` uses `import.meta.env.VITE_API_BASE_URL ?? API_BASE_DEFAULT`; `vite.config.ts` and
      `playwright.config.ts` import from the generated file.
- [x] `e2e/helpers.ts` exports `ask`, `seriousOrCritical`, `fmtViolations`; specs navigate with
      `page.goto("/")` (config `baseURL`) and drop `const UI`. `login.spec.ts` still imports the base `test`.
- [x] `scripts/_api.py`: `api_base() -> str`, `require_stack() -> dict` (the shared health preamble),
      `post_chat(payload: dict, timeout: float) -> dict`; `live_smoke.py` and `eval_live.py` use it.
- [x] `live_smoke.main` (153 lines) becomes a `CHECKS: list[Callable[[], None]]` of one function per
      scenario (`check_s1`, `check_s15`, `check_s16`, `check_s17`, `check_trend`, `check_ambiguity`,
      `check_non_default_model`) and a ≤ 20-line `main` that runs them. Same calls, same assertions,
      same live budget (tests/CLAUDE.md).
- [x] Run `make gen-check`, `make typecheck-ui`, `make ui-test`, Playwright. *(Playwright 50/50 once
      live calls were routed through OpenRouter — P77.)*

### Phase 2 — Shared scaffolding

#### T2.1 One FastAPI scaffold for all nine apps (R-17, R-08, BUG-1)
**Files:** modify `shared/service.py`, `shared/errors.py`, `madrisk_app/main.py`,
`gateway_app/{main,invoke}.py`, `knowledge/atlatica/retrieval/main.py`, `api_app/main.py`;
create `tests/contract/test_error_envelope.py`.

**Interfaces — produces:**
```python
def install_common(app: FastAPI, service_name: str, *,
                   ready_checks: Mapping[str, Callable[[], bool | Awaitable[bool]]],
                   fault_injection: bool = False,
                   validation_message: str = "Invalid request.") -> None
def error_body(code: ErrorCode | str, message: str, correlation_id: str,
               details: dict | None = None) -> dict          # the ONLY place the envelope dict is built
def correlation_id_of(request: Request) -> str
```
- [x] Test first (parametrised over all nine apps): a request with an out-of-range or missing query
      parameter returns 422 with `{"error": {"code": "VALIDATION_ERROR", "correlation_id": …}}` and
      echoes `X-Correlation-ID`. Fails today on the six simulators, the gateway and retrieval.
- [x] `install_common` registers the `RequestValidationError` handler; simulators pass
      `fault_injection=True`; the gateway, retrieval and API pass `False`.
- [x] Delete the four hand-written copies and madrisk's `_envelope_kwargs` / `_validate_date`.
- [x] `ChennAIError.to_error_response` and `invoke.py:104` build through `error_body`.
- [x] The API keeps its message `"Invalid chat request."` via `validation_message`.
- [x] Run `make test-contract`, `tests/evaluation/test_failure_modes.py` (F1/F4 use the fault hook).

#### T2.2 One HTTP helper (R-16, R-36 part)
**Files:** create `shared/http.py`, `tests/contract/test_http_helper.py`; modify
`agents/_runtime/gateway.py`, `agents/_runtime/retrieval_client.py`, `gateway_app/invoke.py`, `ingest.py`.

**Interfaces — produces:**
```python
def async_client(timeout: float) -> httpx.AsyncClient        # per-call lifetime (P45); one place to change later
def sync_client(timeout: float) -> httpx.Client
def safe_json(resp: httpx.Response) -> dict                  # {} on non-JSON
def correlation_headers(correlation_id: str, fault: str | None = None) -> dict[str, str]
def parse_error(body: dict, status_code: int) -> tuple[str, str]     # (code, message)
```
- [x] Both `_safe_json` copies and `invoke._extract_error` are deleted in favour of these.
- [x] `RetrievalClient` methods return the typed models from `chennai_platform.contracts.retrieval`
      (`EntityResolveResponse`, `ConceptSearchResponse`, `LineageTraversalResponse`,
      `ConceptDetailResponse`, `VarianceResponse`) or `None`; a schema-invalid body is `None` plus a
      logged `MALFORMED_UPSTREAM`. Callers in `orchestrator.py` and `knowledge_tools.py` switch from
      `.get("items")` to attributes.
- [x] **Breaks:** `monkeypatch.setattr(rc.httpx, "AsyncClient", …)` (`test_retrieval_client.py:49`)
      → patch `chennai_platform.shared.http.async_client`. `FakeRetrieval` and its `Down` subclass
      in `tests/integration/test_orchestrator_atlatica_enrichment.py:35-60,108` return dicts → build
      the contract models instead (add `tests/_helpers.py::retrieval_models(...)`).

#### T2.3 Simulators: framework dependencies instead of copy-paste (R-20, R-37, R-09, BUG-8)
**Files:** modify six `services/*/{db,main,seed_loader}.py`, `services/CLAUDE.md`.
- [x] *(Done as an `async def` generator — a sync one runs in a worker thread and sqlite3 refuses
      the cross-thread connection; see P67.)* Each `db.py` gains `def get_conn() -> Iterator[sqlite3.Connection]` (open, `yield`, close);
      every route takes `conn: sqlite3.Connection = Depends(db.get_conn)`. All 37 `try/finally` blocks go.
- [x] Date parameters become `as_of_date: IsoDate = None`, where `shared/service.py` defines
      `ISO_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"` and
      `IsoDate = Annotated[str | None, Query(pattern=ISO_DATE_PATTERN)]`. Keep the type `str` with a
      pattern — **not** `datetime.date`, which accepts a different set of inputs than today's regex.
      Delete the three `_ISO_DATE_RE`. With T2.1 in place a bad value is a canonical
      `VALIDATION_ERROR` whose `details.errors` names the parameter; only the message text changes.
      Update any test that pins the old message (`grep -rn "must be ISO\|ISO date" tests`).
- [x] limmon's `severity` keeps its case-insensitive behaviour: leave it a `str` validated in the
      route (a `Literal` would reject the lowercase values accepted today).
- [x] Replace each `"1970-01-01"` fallback with `raise UpstreamUnavailableError(f"{SOURCE_SYSTEM} has
      no loaded data.")`. Test: an empty database returns 503 `UPSTREAM_UNAVAILABLE`, never a dated envelope.
- [x] Move route groups into `APIRouter`s where a `create_app` exceeds 60 lines (madrisk, marina,
      atlas-lineage, work-management), leaving `create_app` as wiring.
- [x] `connect` / `db_ready` stay per service by design (see §8). `make gen` (routes are re-read).
- [x] Run `make seeds && make test-contract`, then `make dev-up && make test`.

#### T2.4 Gateway: decompose `execute_tool`; no import-time identity (R-31, R-34, R-02)
**Files:** modify `gateway_app/{invoke,stdio_server,settings}.py`, `mcp/CLAUDE.md`.
- [x] `execute_tool` (79 lines) becomes four named steps, each raising the same `ChennAIError` and
      writing the same audit record as today: `_lookup(tool_name, agent) -> ToolSpec` (unknown tool,
      scope) → `_parse_input(spec, arguments) -> BaseModel` → `_call_upstream(spec, parsed, headers)
      -> httpx.Response` → `_to_outcome(spec, resp, correlation_id) -> ToolOutcome`.
- [x] `stdio_server.py`: the module-level `AGENT = os.environ.get(...)` and `server` globals become
      `build_server(agent: str | None) -> Server`; `main()` reads the agent identity and the
      correlation-ID fallback from `load_settings()` and calls it. The two logging/regex loops at
      import move into `main()` / `build_server`.
- [x] *(Already done in P66: the file is deleted and `ToolSpec.base_url` resolves per call.)*
      `gateway_app/settings.py` shrinks to a function `upstream_urls(settings) -> Mapping[str, str]`;
      `registry.py` resolves `ToolSpec.base_url` lazily (store `source_system`, look the URL up at
      call time) so the registry no longer captures URLs at import.
- [x] Run `tests/contract/test_mcp_stdio.py`, `tests/integration/test_gateway*.py`,
      `test_mcp_stdio_agent.py`; `make gen-check` (the generator imports the registry).

#### T2.5 Knowledge: one embedder module; decompose ingestion (R-28, R-31, BUG-12)
**Files:** create `knowledge/atlatica/embedding.py`; modify `knowledge/atlatica/{ingestion/ingest,retrieval/main,retrieval/store}.py`.
- [x] `embedding.py` owns `Embedder` and `default_embedder()`; ingestion and retrieval both import
      it, and retrieval no longer imports the ingestion CLI module.
- [x] `default_embedder` logs the exception type once when it falls back to lexical-only (BUG-12).
- [x] `ingest.transform` (87 lines) splits by node family (`_attribute_nodes`, `_entity_nodes`,
      `_lineage_nodes`, `_enriched_nodes`); `put_node`'s 12 parameters become one `NodeRow` dataclass
      whose fields are `graph_store.NODE_COLUMNS`.
- [x] Run `tests/integration/test_atlatica.py` (round-trip: delta ≡ full rebuild) and
      `test_retrieval_client.py`.

### Phase 3 — Agent roster and importable specialists

#### T3.1 One roster (R-05, R-22, R-24) — **ADR**
**Files:** create `agents/roster.py`, `tests/integration/test_roster.py`; modify `agents/load.py`,
`orchestrator.py`, `evaluator/roster.py`, `api_app/main.py`, `scripts/gen_artifacts.py`,
UI `types.ts`, `ModelPane.tsx`, `agents/CLAUDE.md`.

**Interfaces — produces:**
```python
@dataclass(frozen=True)
class AgentInfo: name: str; label: str; purpose: str; keywords: tuple[str, ...]; module: str
ROSTER: tuple[AgentInfo, ...]                 # declared in DISPLAY order (today's _ALL_AGENTS / UI order)
ROUTE_ORDER: tuple[str, ...]                  # today's _ROUTES order — keyword-match precedence and claim order
PROMPT_ORDER: tuple[str, ...]                 # today's _AGENT_PURPOSE order — router prompt, manifest, evaluator roster
ORCHESTRATOR: Final = "orchestrator"
def specialist_names() -> tuple[str, ...]            # display order
def model_selectable_agents() -> frozenset[str]      # ORCHESTRATOR + specialists
def info(name: str) -> AgentInfo                     # KeyError → ValueError("Unknown agent …")
```
The three orders differ today (`_ROUTES`: limmon, capital-rwa, gsst-hvar, release-notes, jira,
nse-stress; `_AGENT_PURPOSE`: nse-stress, limmon, capital-rwa, gsst-hvar, jira, release-notes;
`_ALL_AGENTS` and the UI: nse-stress, limmon, jira, capital-rwa, gsst-hvar, release-notes). All three
are kept as explicit data in this one file — collapsing them changes routing precedence and prompt
text, so it is deferred to T8.2. A test asserts each order is a permutation of `ROSTER`.
- [x] Tests: `classify()` returns the same list as before for every question in
      `tests/evaluation/scenarios.py`; `AGENT_SCOPES` keys equal `model_selectable_agents()`;
      T0.5's router, manifest and evaluator-roster snapshots are unchanged.
- [x] `_ROUTES`, `_ALL_AGENTS`, `_AGENT_PURPOSE`, `_MODEL_AGENTS`, `AGENT_NAMES`, `_AGENT_FILES` are
      deleted. `evaluator/roster.py` imports `agents.roster` — the cycle (R-22) is gone, and its
      function-level imports move to module top.
- [x] `gen_artifacts.py` emits `roster.generated.ts`; `types.ts` and `ModelPane.tsx` import from it.
- [x] **Breaks:** `orchestrator._ROUTES` (one test); `from agents.orchestrator.orchestrator import
      classify` keeps working until T5.1.

#### T3.2 Make specialists importable; retire the file loader (R-27) — **ADR**
**Files:** `git mv` `agents/{nse-stress,capital-rwa,gsst-hvar,release-notes}` →
`agents/{nse_stress,capital_rwa,gsst_hvar,release_notes}`; add `__init__.py` to all six; modify
`agents/load.py`, `agents/__init__.py`, `scripts/gen_artifacts.py`, root `CLAUDE.md` §2 text,
`agents/CLAUDE.md` headings, `.claude/agents/*.md` path globs.
- [x] Agent **names** (wire tokens: `"nse-stress"`) do not change; only directories do.
      `AgentInfo.module` is e.g. `"agents.nse_stress.agent"`.
- [x] `load_agent_module(name)` becomes `importlib.import_module(info(name).module)`; the cache, lock
      and `preload_all` bodies are deleted (Python's import system is the cache). Keep the two
      function names as the seam — nine tests import `load_agent_module`.
- [x] Test: `test_every_roster_module_imports_and_builds_a_spec`.
- [x] `make gen`; run `make test`, `make eval-fast`.

### Phase 4 — The harness

#### T4.1 `RunContext` (R-35)
**Files:** create `agents/_runtime/context.py`, `tests/integration/test_run_context.py`.

**Interfaces — produces:**
```python
class ChatLLM(Protocol):                       # what the code needs from an OpenAI-compatible client
    chat: Any

@dataclass(frozen=True)
class TurnRequest:
    question: str
    history: tuple[ChatTurn, ...] = ()          # ChatTurn from chennai_platform.contracts.chat
    memory_context: str | None = None
    agent_models: Mapping[str, str] = field(default_factory=dict)

@dataclass(frozen=True)
class RunContext:
    correlation_id: str
    llm: ChatLLM
    default_model: str
    gateway: GatewayClient                      # Protocol from T4.5
    resolver: RegistryResolver
    retrieval: RetrievalClient | None = None
    settings: Settings = field(default_factory=load_settings)
    def model_for(self, agent: str, request: TurnRequest) -> str
```
- [x] Nothing consumes it yet; T4.4, T4.6 and T5.5 switch signatures over. Tests: `model_for`
      falls back to `default_model`; the dataclass is frozen.

#### T4.2 One LLM call site (R-14, R-10, BUG-12)
**Files:** modify `shared/llm.py`; create `tests/contract/test_chat_complete.py`; modify the 9 call sites.

**Interfaces — produces:**
```python
@dataclass(frozen=True)
class CallOptions:
    tools: list[dict] | None = None; json_mode: bool = False
    temperature: float = 0.0; extra_body: dict | None = None

async def chat_complete(client: Any, *, model: str, messages: list[dict],
                        options: CallOptions = CallOptions()) -> Any
    # returns resp.choices[0].message; applies model_call_kwargs(model); tool_choice="auto" iff options.tools
def parse_json_reply(message: Any, schema: type[T]) -> T | None     # Pydantic-validated; None on any failure
def assistant_message_dict(message: Any) -> dict                    # replaces both _assistant_msg_to_dict copies
```
- [x] *(Unit assertions added in `test_chat_complete.py`; the Luna file's end-to-end cases were left in place — P69.)* Tests: kwargs for a listed model are forwarded (move the assertions of
      `test_model_selection_luna.py` here and keep one end-to-end case there); `tools=None` sends no
      `tool_choice`; `json_mode=True` sends `response_format={"type": "json_object"}`.
- [x] **Review-focus 5:** `test_cancellation_propagates` — a fake client whose `create` awaits
      forever is cancelled; `chat_complete` raises `CancelledError`.
- [x] `llm_route`, `_extract_facts` and the evaluator parse replies with `parse_json_reply` into
      `RouteDecision`, `UserFacts`, `ArgumentsVerdict` (Pydantic models defined beside each caller).
- [x] Every fail-soft `except Exception` on an LLM call logs the exception **type** with the
      correlation ID before falling back (BUG-12).
- [x] Test doubles need no change: they implement `chat.completions.create`, which the wrapper calls.

#### T4.3 One tool loop (R-30)
**Files:** create `agents/_runtime/tool_loop.py`, `tests/integration/test_tool_loop.py`.

**Interfaces — produces:**
```python
@dataclass(frozen=True)
class ToolCall: id: str; name: str; arguments: dict; arguments_valid: bool

Dispatch = Callable[[ToolCall], Awaitable[dict]]           # returns the JSON-serialisable tool result

@dataclass(frozen=True)
class LoopOutcome: text: str; messages: list[dict]; exhausted: bool

FINALIZE_PROMPT: Final = "Now write the final answer for the user."

@dataclass(frozen=True)
class LoopSpec:
    tools: list[dict] | None; dispatch: Dispatch; max_iters: int; finalize_on_exhaustion: bool
    temperature: float = 0.0

async def run_tool_loop(llm: ChatLLM, *, model: str, messages: list[dict], spec: LoopSpec) -> LoopOutcome
```
- [x] **Review-focus 4** tests: (a) unparseable arguments → `dispatch` still called once with
      `arguments == {}` and `arguments_valid is False`; (b) calls are dispatched strictly in the order
      the model returned them, sequentially (P45); (c) `max_iters` reached with
      `finalize_on_exhaustion=True` makes exactly one more tool-less call; (d) with `False`, returns
      `exhausted=True` and the last text.
- [x] Ledger recording stays in each `dispatch` (the code that makes the call writes the record —
      agents/CLAUDE.md rule 3); the loop itself records nothing.

#### T4.4 Split the harness; move domain out (R-26, R-29, R-32) — **ADR**
**Files:** `git mv agents/_runtime/loop.py agents/_runtime/harness.py`; create
`agents/_runtime/{tools,narration}.py`, `agents/domain/{persona,claims}.py`; modify
`agents/_runtime/{__init__,results,ledger}.py`, six specialists, `agents/CLAUDE.md`.

**Interfaces — produces:**
```python
# agents/_runtime/tools.py — every synthetic tool, descriptor + handler, in one module
@dataclass(frozen=True)
class RuntimeToolDef: name: str; descriptor: dict; handler: Callable[..., Awaitable[dict] | dict]
def calculator_tool(field_hint: str) -> RuntimeToolDef            # field_hint supplied by the domain
def resolve_tool() -> RuntimeToolDef
def calculate(expression: str, names: Mapping[str, Any]) -> dict
def extract_rows(grounded: Mapping[str, Any], list_keys: Sequence[str]) -> list[dict]
def to_openai_tools(descriptors: list[ToolDescriptor], names: Sequence[str]) -> list[dict]

# agents/_runtime/harness.py
@dataclass(frozen=True)
class AgentSpec:
    name: str; system_prompt: str; gateway_tool_names: tuple[str, ...]
    data_tools: tuple[str, ...]; claim_builder: ClaimBuilder
    nudge: str; source_display: str
    narration_system: str; capability_message: str        # REQUIRED — no credit-risk default in the harness
    calculator_field_hint: str; row_list_keys: tuple[str, ...] = ("items", "snapshots", "rows")
    result_builder: ResultBuilder | None = None            # None → build_standard_result
    max_iters: int = 5

@dataclass(frozen=True)
class BuiltResult: status: AgentStatus; claims: list[Claim]; warnings: list[str]; limitations: list[str]

async def run_agent(spec: AgentSpec, request: TurnRequest, ctx: RunContext,
                    guard: ToolFirstGuard | None = None) -> AgentResult

# agents/_runtime/narration.py
@dataclass(frozen=True)
class Grounding:                                   # everything the tool loop established this turn
    data: Mapping[str, Any]; resolutions: Mapping[str, ResolvedEntity]; warnings: Sequence[str]

async def narrate(spec: AgentSpec, request: TurnRequest, ctx: RunContext, model: str,
                  grounding: Grounding, invocations: list[ToolInvocation]) -> str
```
Every signature above stays within T0.4's six-parameter limit.
- [x] `run_agent` reads as five named steps, each its own function of ≤ 40 lines:
      `_build_messages` → `_run_data_loop` → `_assemble` → `_narrative_for` → `_to_result`.
- [x] `agents/domain/persona.py` owns `NARRATION_SYSTEM` (bands rendered via `bands_sentence()`),
      `CALCULATOR_FIELD_HINT`, `DEFAULT_CAPABILITY_MESSAGE`; `agents/domain/claims.py` receives
      `fx_rate_claims`, `document_claims`, `money_claim_text`, `hierarchy_status_rollup` from `results.py`.
- [x] `ledger.RUNTIME_TOOLS` and `evaluator/checks.RESOLUTION_TOOLS` derive from `RuntimeTool` /
      `KnowledgeTool` (T1.3).
- [x] **Prompt text is byte-identical** in this task: T0.5's snapshots must pass without being
      regenerated, including the narration prompt now assembled from `bands_sentence()`.
- [x] **Breaks:** `from agents._runtime.loop import _extract_rows | _execute_tool_call | _narrate`,
      `from agents._runtime import loop as runtime_loop`, `loop._narrate` patches (5 test sites).

#### T4.5 Gateway client package; one instance per process (R-15, R-38)
**Files:** `git mv agents/_runtime/gateway.py agents/_runtime/gateway/…`; create
`gateway/{__init__,types,http,stdio}.py`, `tests/contract/test_gateway_client_parity.py`; modify
`gateway_app/stdio_server.py`.

**Interfaces — produces:**
```python
# types.py
class ToolDescriptor(TypedDict): name: str; description: str; input_schema: dict
@dataclass
class ToolInvocation: …                              # unchanged fields
class GatewayClient(Protocol):
    async def list_tools(self, agent: str | None = None) -> list[ToolDescriptor]: ...
    async def invoke(self, tool_name: str, arguments: dict, agent: str | None,
                     correlation_id: str) -> ToolInvocation: ...
    async def aclose(self) -> None: ...
# __init__.py
def make_gateway_client(settings: Settings) -> GatewayClient
```
- [x] **Review-focus 3:** parametrise one test over both transports — the same successful call and
      the same `NOT_FOUND`, `VALIDATION_ERROR`, `SCOPE_ERROR` calls yield equal `ToolInvocation`s
      (ignoring `duration_ms`).
- [x] **Review-focus 2:** `test_stdio_client_survives_a_new_event_loop` — invoke in one
      `asyncio.run`, then again in a second; both succeed and no child process is left running.
- [x] stdio error channel: read the installed `mcp` 1.28 server docs first. If a `call_tool` handler
      may return a result flagged `isError` with the structured JSON as its text, do that and delete
      `_parse_json_text`'s brace-scan; keep the `"validation error"` sniff only for the SDK's own
      pre-validation message, isolated in one named function. If not, leave the channel as is and
      record why in the ADR for T4.4.
- [x] *(Specialists done; the orchestrator's own default and the API's two calls stay until T5.5/T5.6 — P69.)* Specialists and the orchestrator no longer default `gateway=None → make_gateway_client()`;
      the client arrives on `RunContext`.

#### T4.6 Thin specialists (R-19, R-33, BUG-5)
**Files:** modify six `agents/*/agent.py`, `agents/_runtime/results.py`.
- [x] Each module exports `SPEC: AgentSpec` and `async def answer(request: TurnRequest, ctx:
      RunContext, guard: ToolFirstGuard | None = None) -> AgentResult` (one line: `run_agent(SPEC, …)`).
      `build_spec()` stays as `return SPEC` for `gen_artifacts.py` and the evaluator roster.
- [x] *(Deviation, P69: nse-stress keeps its own `result_builder` sharing `failure_result`; the per-round builder would change trend-turn output.)* nse-stress: express `_build_result` as a `claim_builder` over `build_standard_result`. Split
      the claim construction into `_nse_round_claims`, `_overview_claims`, `_list_claims`,
      `_stress_claims`, `_intraday_claims`, `_product_claims`, each ≤ 40 lines.
- [x] Test first (BUG-5): in nse-stress a failed `stress.get_scenario` yields a limitation naming
      Stress Analyzer and a failed resolution yields the P53 wording; in limmon a failed
      `marina.get_fx_rates` names Marina Data. `build_standard_result` labels a failure with
      `tool_source_label(last.tool)` (T1.3) instead of the agent's fixed `source_display`.
- [x] Pin the unchanged cases too: a failed tool from the agent's own system still produces exactly
      today's sentence (`"LimMon"`, `"Marina Data"`, `"JIRA/Confluence"`, `"MadRisk Credit"`).
      `source_display` remains only for the resolution-failure sentence.
- [x] capital-rwa `_build_claims` (88 lines) splits per tool: `_capital_claims`, `_rwa_claims`,
      `_desk_rwa_claims`, `_query_claims`.
- [x] Run every `tests/integration/test_*agent*`, `test_trend_*`, `test_ws3_tools_double.py`,
      `test_limit_hierarchy_rollup.py`, `make eval`.

#### T4.7 Evaluator on the same types (R-31, R-35, R-36)
**Files:** modify `agents/evaluator/{evaluator,checks,roster,__init__}.py`, `tests/integration/test_evaluator*.py`.

**Interfaces — produces:**
```python
@dataclass(frozen=True)
class Roster: purposes: Mapping[str, str]; scopes: Mapping[str, tuple[str, ...]]     # replaces the loose dict
@dataclass(frozen=True)
class EvaluatorDeps: llm: ChatLLM; model: str; roster: Roster | None; reasoning_effort: str | None; timeout: float
async def evaluate_grounding(request: TurnRequest, result: AgentResult, deps: EvaluatorDeps,
                             correlation_id: str) -> EvaluationVerdict
CHECKS: tuple[Callable[[AgentResult], EvaluationCheck | None], ...]     # one function per check, in display order
def code_checks(result: AgentResult) -> list[EvaluationCheck]            # [c for f in CHECKS if (c := f(result))]
```
- [x] `evaluate_grounding` (77 lines, 9 params) becomes `_ask_model(request, result, deps) ->
      ArgumentsVerdict` plus `_verdict(checks, opinion | None, deps.model) -> EvaluationVerdict`; the
      fail-soft `except` stays around `_ask_model` only, and `CancelledError` is still re-raised.
- [x] `code_checks` (85 lines) becomes five functions: `_tool_called`, `_entity_resolved`,
      `_claim_provenance`, `_claims_trace_to_calls`, `_failures_acknowledged`. Same names, order and
      `detail` strings — the existing `test_evaluator_checks.py` assertions pass unchanged.
- [x] `deps.timeout` replaces the module constant; **Breaks:** `monkeypatch.setattr(ev,
      "EVALUATOR_TIMEOUT_SECONDS", 0.05)` (`test_evaluator.py:119`) → pass `timeout=0.05` in `EvaluatorDeps`.
- [x] The evaluator `_SYSTEM` prompt (1 969 characters) is unchanged here; it is shortened in T8.2.

### Phase 5 — The orchestrator

Each split is a move with no logic change. After each: `make eval-fast`, `tests/integration/test_orchestrator_*`,
`test_streaming_routing.py`, `tests/evaluation/test_cross_domain.py`.

#### T5.1 `prompts.py` and `routing.py` (R-25)
- [x] Move the four orchestrator prompts to `agents/orchestrator/prompts.py` unchanged (snapshot-tested).
- [x] `routing.py`: `classify(question) -> list[str]`; `async llm_route(request, ctx, model) ->
      RouteDecision | None` where `RouteDecision` is `Conversational | Data(agents: tuple[str, ...])`;
      `async decide_route(request, ctx, model) -> RouteDecision` holding the "empty → LLM / multi → refine" rule.
- [x] Fix the stale `agent_running:<name>` line in the module docstring (BUG-10).
- [x] **Breaks:** `orch.classify` patches (`test_orchestrator_parallel.py:107`).

#### T5.2 `conversation.py` (R-34, BUG-3)
- [x] `async capability_manifest(gateway) -> str` with **no module cache**; the cached value lives on
      the per-process `AgentRuntime` (T5.6) and is stored only when the tool list was non-empty.
- [x] Test first: gateway unreachable on call 1, reachable on call 2 → call 2's manifest lists tools.

#### T5.3 `lineage.py` and `entities.py` (R-31, BUG-6)
- [x] `lineage.py`: `is_lineage_context`, `lineage_context_reply`, split into `_find_anchor`,
      `_chain_claim`, `_owner_and_document_claims`.
- [x] Test first (BUG-6): with a lineage chain that contains no FX node, the claim text contains no
      FX sentence. The sentence is emitted only when both node names are present in the returned edges.
- [x] The default anchor concept ID comes from `data.canonical` (add `default_lineage_anchor()` to
      its loader), not a literal; same for `ingest.verify`.
- [x] `entities.py`: `detect_ambiguous`, `clarification`.

#### T5.4 `synthesis.py` and `conflicts.py` (R-30, R-31)
- [x] `synthesis.py`: `synthesize`, `enrich_single`, `merge`, `sectioned_narrative`,
      `atlatica_claim`. The enrichment loop is `run_tool_loop` with a `dispatch` that calls
      `knowledge_tools.dispatch` and appends the `ToolCallRecord`.
- [x] `atlatica_claim` becomes a dict of per-tool builders instead of an `if/elif` chain.
- [x] `conflicts.py`: `detect_conflicts` moves as is (rewritten in T7.1).
- [x] **Breaks:** `orch._synthesize`, `orch._enrich_single`, `orch._merge` references in tests
      (9 sites) → `agents.orchestrator.synthesis.<name>`; `from …orchestrator import _detect_ambiguous,
      _detect_conflicts` (one test).

#### T5.5 `fanout.py` and the pipeline (R-31, R-35)
**Interfaces — produces:**
```python
# fanout.py
async def run_specialists(names: Sequence[str], request: TurnRequest, ctx: RunContext,
                          emit: ProgressEmitter, guard_factory: GuardFactory | None) -> list[AgentResult]
# orchestrator.py
class Stage(StrEnum): CLASSIFYING; RESOLVING_ENTITIES; AGENT_STARTED; AGENT_FINISHED; SYNTHESIZING; EVALUATING; FINAL
async def run_orchestrator(request: TurnRequest, ctx: RunContext, *,
                           progress: ProgressCallback | None = None,
                           guard_factory: GuardFactory | None = None,
                           evaluator: EvaluatorDeps | None = None) -> AgentResult
```
- [x] `_orchestrate` becomes a pipeline of named steps, each returning `AgentResult | None`
      ("handled" or "continue"): `_route` → `_try_lineage` → `_try_clarify` → `_run_and_combine`.
- [x] *(Lives in `progress.py`, re-exported by `orchestrator.py`: `fanout.py` emits stages and is imported by the pipeline — P70.)* `Stage` lives in `agents/orchestrator/orchestrator.py` for now and replaces the literal stage
      strings there (`EvaluatorDeps` comes from T4.7). `ChatProgressEvent.stage` stays `str` until
      T7.4 — typing a contract field is a contract change.
- [x] `MAX_CONCURRENT_SPECIALISTS` / `SPECIALIST_TIMEOUT_SECONDS` are read from `ctx.settings`.
- [x] **Breaks:** `orch.load_agent_module` patches (6 sites in 5 files) → `agents.orchestrator.fanout`;
      `orch._orchestrate` (`test_orchestrator_audit.py:64`); the two settings patches; every
      `run_orchestrator(question=…, history=…, llm=…)` call in tests and scripts (≈20 sites) —
      add `tests/_helpers.py::make_ctx(llm, gateway=None, …)` and `make_request(question, …)` first.

#### T5.6 `agents/public.py` — the one seam for the API (R-24)
**Interfaces — produces:**
```python
@dataclass
class AgentRuntime:
    ctx_base: RunContext            # correlation_id filled per turn via dataclasses.replace
    evaluator: EvaluatorDeps | None
    async def run_turn(self, request: TurnRequest, correlation_id: str,
                       progress: ProgressCallback | None = None) -> AgentResult
    async def ready(self) -> dict[str, bool]        # reuses THIS gateway client
    async def aclose(self) -> None
def build_runtime(config: Config, settings: Settings) -> AgentRuntime
def link_entities(runtime: AgentRuntime, message: str) -> list[LinkedEntity]
MODEL_SELECTABLE_AGENTS: frozenset[str]
severity_for                                         # re-exported from agents.domain.thresholds until T7.2
```
- [x] After this task the only `agents` import in `interfaces/api` is `agents.public`; remove the
      `test_no_private_cross_imports` and `test_single_gateway_factory_call` allowlist entries.

### Phase 6 — The API and the UI

#### T6.1 API: wiring-only entry point (R-23, R-34, BUG-2, BUG-12)
**Files:** create `api_app/{deps,chat_service,response,memory_facts,validation}.py`,
`api_app/routes/{__init__,chat,conversations,meta}.py`; rewrite `api_app/main.py`; modify `interfaces/CLAUDE.md`.

**Interfaces — produces:**
```python
# deps.py
@dataclass
class AppState: runtime: AgentRuntime; memory: ConversationMemory | None; config: Config; settings: Settings
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]      # builds AppState onto app.state; closes it
def get_state(request: Request) -> AppState                   # Depends target; builds lazily if warm-up failed
# chat_service.py
async def handle_chat(state: AppState, body: ChatRequest, correlation_id: str,
                      agent_models: Mapping[str, str], progress: ProgressCallback | None = None) -> ChatResponse
# response.py
def result_to_chat(result: AgentResult) -> ChatResponse
# memory_facts.py
async def extract_facts(llm: ChatLLM, model: str, message: str) -> list[Fact]
# validation.py
def validate_agent_models(agent_models: Mapping[str, str] | None) -> dict[str, str]    # raises AgentModelsError
```
- [x] `main.py` is ≤ 40 lines: `FastAPI(lifespan=…)`, CORS from `settings.cors_origins`,
      `install_common`, three `include_router` calls, `app = create_app()`.
- [x] `handle_chat` is three named steps: `_remember_user_turn` → `runtime.run_turn` → `_remember_reply`.
- [x] Test first (BUG-2): `/ready` called twice constructs zero new gateway clients (count calls to
      `make_gateway_client`); the probe uses `state.runtime.ready()`.
- [x] `/ready` logs each failed check's exception type (BUG-12).
- [x] **Breaks:** `from api_app.main import _STATE, app` (3 sites) → a `client_with_state(state)`
      fixture overriding `get_state`; `_severity_from_claims` import → `api_app.response.severity_of`
      (which calls `agents.public.severity_for`);
      `monkeypatch.setattr(api_main, "run_orchestrator", …)` (`test_streaming_routing.py:342`) →
      inject a fake `AgentRuntime`.
- [x] `make gen` (routes are re-read), `tests/integration/test_api_*`, `test_streaming_routing.py`,
      `test_chat_memory.py`, then Playwright.

#### T6.2 API: `as_of_date` on multi-date turns (BUG-7)
- [x] Test first: an `AgentResult` whose claims carry `2026-04-30` then `2026-07-01` maps to
      `ChatResponse.as_of_date == "2026-07-01"` — the same "latest date" rule `severity` already uses.
- [x] Implement in `response.py`. This is a behaviour fix: record it in `implementation-status.md`.

#### T6.3 UI: `App.tsx` by responsibility (R-12, R-31)
**Files:** create `src/storage.ts`, `src/hooks/{useConversations,useChatStream}.ts`,
`src/components/{Composer,MessageList}.tsx` with co-located tests; modify `App.tsx`, `Root.tsx`, `session.ts`.

**Interfaces — produces:**
```ts
// storage.ts
export const KEYS = { conversations: "chennai.conversations.v2", theme: …, session: "chennai.session.v1" } as const;
export function readJSON<T>(store: Storage, key: string, fallback: T): T;
export function write(store: Storage, key: string, value: string): void;    // never throws
// hooks/useConversations.ts
export const DEFAULT_TITLE = "New conversation";
export function useConversations(): { conversations; active; select(id); create(): Conversation;
  rename(id, title); remove(id); clearAll(); updateActive(fn, title?) };
// hooks/useChatStream.ts
export function useChatStream(conv: ReturnType<typeof useConversations>, agentModels: AgentModels):
  { busy: boolean; submit(text: string): Promise<void>; stop(): void };
```
- [x] Storage key **values** do not change (existing users' conversations must still load); a test pins them.
- [x] `App.tsx` becomes layout + wiring, ≤ 150 lines. The two "never inside a `setConversations`
      updater" comments and the `busy` guards move with the code they protect.
- [x] Message list keys become stable ids (`crypto.randomUUID()` assigned at creation), not the index.
- [x] `make typecheck-ui`, `make ui-test`, full Playwright (delete, clear-all, sign-in, a11y, keyboard). *(50/50 — P77.)*

#### T6.4 UI: contract types from the contract (R-36) — **ADR** (dev dependency)
- [x] `make gen` writes `interfaces/analyst-ui/contract/chat.schema.json` from
      `ChatRequest/ChatResponse/ChatProgressEvent/ModelsResponse/ConversationDeleteResponse.model_json_schema()`.
- [x] `npm run gen:types` (`json-schema-to-typescript`, dev dependency) writes
      `src/contract.generated.ts`; `types.ts` re-exports from it and keeps only UI-only types
      (`Conversation`, `ChatMessage`, `PendingMessage`).
- [x] A vitest test regenerates in memory and fails if the committed file differs.

### Phase 7 — Additive contract changes (behaviour-affecting; gated by `make eval` + `make gate`)

#### T7.1 Structured claim facts; conflict detection without regexes (BUG-11) — **ADR**
- [x] `Claim` gains optional `entity_id: str | None` and `metric: str | None` (additive; old results
      still validate). nse-stress sets `metric="nse"`, limmon's ENTITY row sets
      `metric="limit_utilized"`, both with the canonical `counterparty_id`.
      *Done as a nested `Claim.fact: ClaimFact` — LimMon's `value` is a %, so the compared USD figure needs its own field (P72).*
- [x] `detect_conflicts` compares `value` for matching `(entity_id, metric-pair)`; the three regexes
      and `_same_entity` are deleted. The F5 evaluation test must pass unchanged.
- [x] `_label_multi_date` stops inspecting claim text: add `Claim.date_labelled: bool` set by the builder.

#### T7.2 Severity computed where the thresholds live (R-04, R-23) — **ADR**
- [x] `AgentResult` gains optional `severity`; `run_agent` and `merge` set it via `severity_for`
      over the latest-date `%` claims. The API passes it through and deletes its own classification.
- [x] UI badge semantics are unchanged; sync `interfaces/CLAUDE.md` rule 5 and `docs/scenarios.md`.

#### T7.3 Resolve entities in code, once (R-41) — **ADR**
- [x] The orchestrator resolves every unambiguous entity in the question before fan-out (the
      resolver already scans messages) and records each as a `resolve_counterparty` ledger entry.
- [x] `TurnRequest` gains `resolved_entities: tuple[ResolvedEntity, ...]`; `run_agent` seeds
      `resolutions` from it and states them in the system message. The `resolve_counterparty` tool
      stays for names the scan missed.
      *Done as `resolved_entities: Mapping[alias, ResolvedEntity]`, keeping the typed alias for narration (P74).*
- [x] `agents/CLAUDE.md`'s "pass canonical IDs to specialists" becomes true.
- [x] `make eval-live` — passed S7–S9 on `gpt-5.4-nano` via OpenRouter (P77).

#### T7.4 Type the progress stage in the contract (R-36) — **ADR**
- [x] `Stage` moves to `chennai_platform.contracts.chat`; `ChatProgressEvent.stage: Stage`. Wire
      values are unchanged, but the JSON schema gains an enum, so update the contract tests and
      regenerate `contract.generated.ts` (T6.4); `src/progress.ts` keys `PROGRESS_LABELS` by it and
      drops the legacy `agent_running` alias.

### Phase 8 — Prompts as goals (behaviour-affecting; gated by `make eval-live` + `make gate`)

#### T8.1 Rewrite the six specialist prompts (R-39, BUG-10) — **ADR**
- [x] Each prompt has exactly four parts, ≤ 1 200 characters total: **Role** (one sentence) ·
      **Goal** (what a good answer contains) · **Constraints** (what must never happen: no figure
      without a tool result this turn, read-only, the agent's specific refusals from `agents/CLAUDE.md`)
      · **Out of scope** (who to redirect to).
- [x] Delete every "WHAT YOU CAN DO" tool list; anything a tool description lacks moves into that
      tool's `description` in `registry.py` (then `make gen`). LimMon's "TOOL CHOICE" paragraph
      becomes the `limits.get_breaches` exclusion "Do NOT use for one named counterparty — use limits.get_status".
- [x] Delete "the system appends the exact figures"; delete greeting scripts longer than one sentence.
- [x] Shared lines (persona, grounding rule, formatting) come from `agents/domain/persona.py`, composed
      as `compose_prompt(role, goal, constraints, out_of_scope)`.
- [x] Update the prompt snapshots deliberately; tighten `test_prompt_budget` to 1 200.

#### T8.2 Orchestrator and narration prompts (R-40, R-41)
- [x] `_SYNTHESIS_SYSTEM` and `_ENRICH_SINGLE_SYSTEM` are composed from shared fragments
      (`GROUNDING_RULE`, `NO_PROVENANCE_LIST`); the data-quality-anomaly paragraph is deleted from
      both — the rule lives in the `atlatica_data_quality_anomalies` tool description alone.
- [x] Narration: every row handed to the model carries a code-computed `flag`
      (`utilization_flag`); the band definitions leave the prompt.
      *Done as key `utilization_flag`, added by `AgentSpec.annotate` (P76).*
- [x] Evaluator `_SYSTEM` (1 969 characters) is cut to the budget: keep the one question, the alias
      rule and the JSON shape; `tests/integration/test_evaluator.py`'s `MAX_PROMPT_CHARS` assertion still holds.
- [x] Collapse the three roster orders (T3.1) into one and the agent-side source labels (T1.3) onto
      the canonical display names — only if `make eval-fast` routing results are unchanged; otherwise
      keep the explicit orders and say so in the ADR.
      *Done as labels collapsed onto the registry; orders KEPT — collapsing moved the lead specialist on 4 of 14 scenario questions (P76).*
- [x] Acceptance for the phase *(passed via OpenRouter on `gpt-5.4-nano` + `gpt-5.6-luna`; no prompt reverted — P77)*: `make eval-live` (S7–S9) and `make gate` pass on the configured
      model, and the report names that model (root §6). If a rewritten prompt regresses a scenario,
      revert that prompt alone and record the evidence in the ADR — never weaken the assertion.

---

## 7. Definition of done

The Appendix A §7 checklist, each item mapped to the guard that keeps it true after this plan.

- [x] No hard-coded URLs, endpoints or environment-specific literals outside config —
      `test_no_host_literals`, `test_env_read_only_in_settings`; `allowlist.toml` has no entry for either.
- [x] Exactly one client or module per external system — `test_single_llm_call_site`,
      `test_single_gateway_factory_call`, `test_httpx_only_in_clients`.
- [x] No circular or upward imports; nothing imports an entry point — `test_layering`.
- [x] Entry points contain wiring only — `test_function_size` on `api_app/main.py`; review.
- [ ] Infrastructure separated from domain — `test_layering` (harness imports nothing from
      `agents.domain` or any specialist); `grep -nE '\bnse\b|nse_usd|utilization|counterparty' agents/_runtime/harness.py agents/_runtime/tool_loop.py` returns nothing.
      *Open: `test_layering` passes, but the grep still finds 3 lines — the generic
      `resolve_counterparty` synthetic tool's name, imported and dispatched by the harness since T4.4.*
- [x] All tools in one module per component — review against §1; `RuntimeTool`/`KnowledgeTool`/`GatewayTool` are the only name sources.
- [ ] No function too long to summarise in one line — `test_function_size`, ruff `PLR0913/PLR0915/C901`.
      *Open: both pass, but `allowlist.toml` still holds 3 `function_length` entries
      (`build_registry`, `eval_live._run_scenario`, `gen_artifacts.render_ts`).*
- [x] Framework mechanisms over custom equivalents — no `_STATE`, no `_MANIFEST_CACHE`, no file
      loader, no `sys.path` preludes; `Depends`, `APIRouter`, `app.state`, typed query params in use.
- [x] Agent instructions describe goals — `test_prompt_budget`; review each prompt against T8.1's four parts.
- [x] The same standards checked across backend, frontend and agents — §3 plus every guard runs over all trees.
- [x] Tests re-run after refactoring and pass — final run of T0.1's command list, diffed against
      `docs/refactor-baseline.md`; `make gate` and `make eval-live` with the model named.

**Process (Appendix A §8):** `make test-structure` runs in the Stop hook, so a structural regression
fails the same way a behavioural one does. When a review finds a new pattern, add a guard for it in
`tests/structure/` before fixing the first instance — that is how "scan the whole codebase" is enforced.

---

## 8. Considered and not proposed

- **Adopting an agent framework (LangChain / OpenAI Agents SDK).** Rejected in P47; nothing found
  here changes that assessment. The principle behind the standard is met by `RunContext` + one tool loop.
- **Pooled / long-lived HTTP clients.** Deferred in P45 for a real cross-loop failure. `shared/http.py`
  makes the later change a one-file edit.
- **A shared SQLite helper in `platform` for the six simulators.** `platform/CLAUDE.md` forbids DB
  access there, and the simulators are deliberately independent (P5). Fifteen duplicated lines of
  `connect`/`db_ready` per service are accepted; the 37 repeated `try/finally` blocks are removed
  with FastAPI's own dependency mechanism instead (T2.3).
- **`pydantic-settings` for configuration.** Already in the venv transitively and idiomatic, but the
  existing frozen-dataclass `Config` works, tests patch its internals, and it would be a new declared
  runtime dependency. Plain dataclasses in the same style are used; revisit if settings grow validation rules.
- **`import-linter` / `mypy` / `pyright`.** Useful, but none is installed and root §5 notes there is no
  Python type checker. The guard suite needs only `pytest` and `ast`. Adding a type checker is worth
  its own decision once signatures are typed by Phases 4–6.
- **Renaming `agents/_runtime` to a public name.** ~40 import sites for no behavioural gain; the
  leak it causes is closed by `agents/public.py` instead.
- **Splitting `gateway_app/registry.py` (472 lines).** It is one declarative table and already the
  single source of truth with generated docs; length alone is not a defect.
- **Moving sync libSQL memory calls off the event loop.** Already recorded as Phase 5+ backlog
  (`api_app/main.py:539-542`); T6.1 keeps all memory calls in `chat_service.py` so that change stays contained.
- **Refactoring `data/seeds/` generators.** Long, but deterministic, byte-identical output is their
  contract and they are exempt from `test_function_size`. Not worth the regeneration risk.
- **Splitting `styles.css` (2 125 lines).** Tokenised and sectioned; a split is cosmetic.

---

## Appendix A — the standards this plan implements

Reproduced verbatim from the request that commissioned this review, so the spec travels with the plan.

**1. Configuration and constants**
* Define every external endpoint, base URL, and environment-specific value once. Put them in a single config module or environment settings, and never as string literals scattered through the code.
* Build paths from the base. Call sites pass a relative path or a method name, never a full URL.
* Treat repeated literals as a defect. If the same string, number, or magic value appears in more than one place, extract it.
* Read config at the edge. Load environment variables in one place and pass typed settings inward.

**2. One way to do each thing**
* There must be exactly one way to call any external system (backend API, database, third-party service). Two parallel mechanisms for the same job are not allowed.
* Wrap each external system in a dedicated client module (e.g. `api.py` or `client.py`). It owns the base URL, auth, headers, timeouts, retries, and error handling. Everything else calls this module.
* Never import low-level helpers across unrelated modules. For example, a top-level entry point must not import an HTTP `request` helper from a tools module to make its own calls. It should go through the client.

**3. Module organization and dependencies**
* Dependencies flow one way: entry points → orchestration → domain logic → clients and utilities. Lower layers never import from higher layers.
* Entry-point modules (`main`, `app`, `cli`) only wire things together. They parse config, build objects, and start the process. They contain no business logic and are never imported by other modules.
* If module A reaches into module B and B reaches back into A, the boundary is wrong. Extract the shared piece into a third module.
* Each module has one clear responsibility that can be stated in a sentence. If it can't, split it.
* Name modules for what they contain. `api`, `tools`, `harness`, `config`, and `models` are good names. A grab-bag `utils` or an overloaded `main` is not.

**4. Separate infrastructure from business logic**
* Keep generic machinery apart from domain-specific behavior. Agent harnesses, queue consumers, retry logic, and scheduling are infrastructure. Business rules, prompts, and domain tools are domain.
* The harness lives in one module (e.g. `harness.py`) and should be readable top to bottom. It must not be spread across entry points and queue handlers.
* Domain logic must not be tangled into the harness, and the harness must not hard-code domain details. You should be able to understand either one without reading the other.
* Break up unwieldy functions. A function that polls, parses, builds state, runs the agent, handles errors, and reports results (e.g. a `run_queue`) needs decomposition into named steps, each doing one thing.
* All tools live in one place (`tools.py`), not scattered across modules.

**5. Use the framework's idioms**
* Before writing custom plumbing, check whether the framework already provides the mechanism. Hand-rolled state passing, globals, and monkey-patching are red flags.
* Pass run-scoped state through the framework's supported channel. In LangChain 1.x, define a context schema, pass it as `create_agent(..., context_schema=RunContext)`, and have tools take `runtime: ToolRuntime[RunContext]`. Do not use module-level globals or ad hoc closures.
* Pin and read the docs for the version in use. Don't write code against how an older version worked.
* Prefer typed objects (dataclasses, Pydantic models, TypedDicts) over loose dicts and positional tuples for anything crossing a module boundary.

**6. Agent design: goals over scripts**
* Prompts and instructions state the goal, constraints, and success criteria. They don't list a fixed sequence of steps.
* If the instructions read like a procedure, write code instead. A deterministic workflow belongs in code, where it can be tested, versioned, and debugged. Use an agent only where judgment is needed.
* Give the agent good tools and clear context, then let it decide how to use them. Put the effort into tool design (clear names, focused scope, useful error messages) instead of long prompts.
* Keep guardrails as constraints, such as what must never happen, what needs approval, and what to return, rather than as a choreographed workflow.
* Keep prompts short enough to review in one sitting. A prompt that needs scrolling to understand is probably over-prescriptive.

**7. Review and "definition of done" checklist** — before any PR is opened or approved, confirm each item:
* [ ] No hard-coded URLs, endpoints, or environment-specific literals outside config.
* [ ] Exactly one client or module for each external system.
* [ ] No circular or upward imports, and no module imports from an entry point.
* [ ] Entry points contain wiring only.
* [ ] Infrastructure (harness, queue, retries) is separated from domain logic.
* [ ] All tools are in one module.
* [ ] No function is long enough that its purpose can't be summarized in one line.
* [ ] Framework-provided mechanisms are used instead of custom equivalents.
* [ ] Agent instructions describe goals, not step-by-step scripts.
* [ ] The same standards were checked across all components (backend, frontend, agent), not just the one that was changed.
* [ ] Tests were re-run after refactoring and pass.

**8. Process rules to prevent recurrence**
* Review for structure, not just behavior. Passing tests do not mean the code is acceptable. A reviewer (human or AI) must explicitly check the checklist above.
* A refactor is not done until the whole codebase has been scanned for the same pattern. When one issue is found, search for it everywhere.
