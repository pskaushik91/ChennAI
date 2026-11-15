# Agent Canvas Implementation Plan
> Part of **ChennAI** · map: [root CLAUDE.md](CLAUDE.md) · records: [decisions](docs/architecture/decisions.md) · [status](docs/implementation-status.md)

The design and task-by-task plan for **Agent Canvas**: a tree view of the orchestrator, the six
specialists and the grounding evaluator, where a user views each agent's model, prompt, tools and
settings and edits the safe subset. Written 2026-11-15 against commit `a8c813d` (branch `mvp`).
**§1–§4 are a point-in-time record (root §9.8). §5–§8 are the live tracker: tick the checkboxes as
tasks land.**

> **For agentic workers:** implement task-by-task, in phase order; steps use checkbox (`- [ ]`)
> syntax. This repo's practice is `/feature-dev` in auto mode, entering at its implementation phase.
> Read root `CLAUDE.md` and the component `CLAUDE.md` named in each task before touching it. This
> file is self-contained: the design conversation that produced it is not available to you.

**Goal:** A user opens the canvas, sees the agent hierarchy, clicks an agent, and edits its model
and prompt (saved server-side for everyone), with tools shown read-only, full revision history, and
one-click reset to the code defaults.

**Architecture:** A new pure store component `agentconfig/` (mirroring `memory/`) holds saved
overrides as append-only revisions. The API loads the current revision at the start of every turn
and injects it into `TurnRequest`, so agents stay data-free; code defaults remain the Python
constants and are byte-identical when nothing is saved. The UI is a hand-built tree (CSS grid + SVG
connectors, the `SystemArchitecture` technique) with an inspector panel.

**Tech stack:** unchanged — Python + FastAPI + Pydantic, libSQL via `libsql-client`, React 18 +
TypeScript + Vite, pytest + anyio, vitest, Playwright + axe. **No new dependency.**

**Spec:** §1–§3 of this file. Root [CLAUDE.md](CLAUDE.md) §3 hard rules win wherever the two disagree.

## Index
- [1. Design decisions](#1-design-decisions-settled-with-the-user)
- [2. What is editable](#2-what-is-editable)
- [3. Contracts and interfaces](#3-contracts-and-interfaces)
- [4. Global constraints and review focus](#4-global-constraints-and-review-focus)
- [5. Phase 1 — read-only canvas](#5-phase-1--read-only-canvas)
- [6. Phase 2 — saved editing](#6-phase-2--saved-editing)
- [7. Phase 3 — revision history and revert](#7-phase-3--revision-history-and-revert)
- [8. Phase 4 — extra settings](#8-phase-4--extra-settings)
- [9. Final acceptance](#9-final-acceptance)

---

## 1. Design decisions (settled with the user)

| # | Decision | Why |
|---|---|---|
| A | **Edits are server-wide**, saved in a store, applied to every user's next turn. | User's choice over per-browser, per-request overrides. |
| B | **Tools are read-only.** | Scope is enforced by the gateway's `AGENT_SCOPES` (another component, structure-tested) and each agent's claim builder is coded against specific tools. |
| C | **Evaluator model and prompt are view-only.** | It runs on a second provider so no model audits itself (P58–P60); its reply is a strict JSON contract. |
| D | **Router prompt is view-only.** | It is a JSON contract assembled from the roster. |
| E | **Every existing constraint line is locked**, shared and per-agent. Users edit role, goal, out-of-scope, and may *add* instructions. | Several per-agent constraints are safety boundaries (LimMon declines limit changes; Capital & RWA gives no compliance verdict; GSST/HVAR never predicts). |
| F | **Hand-built tree, no graph library.** | Eight fixed nodes need no pan/zoom/drag; keeps axe and keyboard rules (UI requirement 9) under control. |
| G | **The canvas replaces the Models pane** in Phase 2. Phase 1 leaves the pane alone. | One home for per-agent config; model-selection semantics change once. |
| H | **Reset to default** removes saved edits, so agents follow the code (and `config/models.toml`) as it is *at that time* — not a snapshot of the day the edit was made. | Only changed fields are stored. |
| I | **Revert** (Phase 3) writes an old revision's config as a *new* revision. | History is append-only. |
| J | **Temperature is not editable.** | Per-model provider quirks (P50). |

**Accepted risks — state them in the decision record, do not soften them:**
- Code still owns claims, provenance, severity badges, the tool ledger and the evaluator's code
  checks; no prompt edit can change those. But **nothing in code verifies the model-written
  narrative**: "figures verbatim" and "no advice" are carried by prompt text only
  (`agents/_runtime/narration.py`, `agents/orchestrator/synthesis.py`). An edit can degrade the
  wording. Mitigations: locked rule lines, and a marker on every answer produced under saved edits.
- **There is no authentication** (root rule 10). Anyone who can reach the API can change every
  user's answers. The demo sign-in gate protects nothing and must never be described as doing so.
  Mitigation: a `services.toml` switch that makes the canvas read-only for a deployment.
- Saved edits **persist across runs**, so test suites and live acceptance must run on an empty store.

## 2. What is editable

| Item | Orchestrator | Specialists | Evaluator |
|---|---|---|---|
| Model (from `[selectable].models`) | Edit | Edit | View |
| Prompt sections | `conversation`, `synthesis`, `enrich` edit · `router` view | `role`, `goal`, `out_of_scope` edit · up to 5 added instructions | View |
| Locked rule lines | View | View | n/a |
| Tools | View (knowledge tools) | View (gateway + runtime tools) | none |
| Routing keywords, purpose, timeout | View | View | View (timeout) |
| Max tool iterations (Phase 4) | n/a | Edit, 1–8 | n/a |
| Enabled (Phase 4) | n/a (always on) | Edit | Edit |

Section length bounds (characters, enforced at the API on save, served to the UI as `max_chars`):
`role` 200 · `goal` 900 · `out_of_scope` 300 · each added instruction 240 (max 5) ·
`conversation` 600 · `synthesis` 600 · `enrich` 500.

## 3. Contracts and interfaces

All new contract models live in **`platform/chennai_platform/contracts/agent_config.py`**, are
exported from `contracts/__init__.py`, and are added to `render_chat_schema()` in
`scripts/gen_artifacts.py` so the UI types are generated (never hand-written).

```python
class PromptOverride(BaseModel):
    sections: dict[str, str] = {}             # section id -> replacement text (sparse)
    extra_instructions: list[str] = []        # specialists only

class AgentOverride(BaseModel):               # sparse: an absent field means "code default"
    model: str | None = None
    prompt: PromptOverride | None = None
    max_iters: int | None = None              # Phase 4 (1..8)
    enabled: bool | None = None               # Phase 4

class AgentConfigDocument(BaseModel):         # what the store persists per revision
    agents: dict[str, AgentOverride] = {}     # keys: "orchestrator", specialist names, "evaluator"

class PromptSection(BaseModel):
    id: str; label: str; text: str            # text = the code default
    editable: bool; max_chars: int

class ToolInfo(BaseModel):
    name: str; kind: Literal["gateway", "runtime", "knowledge"]
    source_system: str | None = None; description: str | None = None

class AgentNode(BaseModel):
    name: str; label: str; kind: Literal["orchestrator", "specialist", "evaluator"]
    purpose: str
    default_model: str | None; model_editable: bool
    prompt_sections: list[PromptSection]; locked_rules: list[str]; max_extra_instructions: int
    tools: list[ToolInfo]; keywords: list[str]
    max_iters: int | None; timeout_seconds: float | None
    override: AgentOverride | None = None     # the saved edits for this node
    modified: bool = False

class AgentCanvasResponse(BaseModel):
    revision: int                             # 0 = nothing saved
    writable: bool; store_available: bool
    selectable_models: list[str]; nodes: list[AgentNode]; correlation_id: str

class AgentConfigUpdate(BaseModel):           # PUT body: REPLACES that agent's whole override
    expected_revision: int; override: AgentOverride

class AgentConfigStamp(BaseModel):            # on ChatResponse.agent_config (Phase 2)
    revision: int; edited_agents: list[str]; evaluator_disabled: bool = False

class RevisionInfo(BaseModel):                # Phase 3
    revision: int; created_at: str
    action: Literal["save", "reset", "reset_all", "revert"]; agents_changed: list[str]
```

**Routes** (`interfaces/api/api_app/routes/agents.py`, registered in `main.py` beside `meta`,
`chat`, `conversations`):

| Phase | Route | Behaviour |
|---|---|---|
| 1 | `GET /api/v1/agents` | `AgentCanvasResponse`. Unconfigured API → 503 `UPSTREAM_UNAVAILABLE`. |
| 2 | `PUT /api/v1/agents/{agent}` | Body `AgentConfigUpdate` → new `AgentCanvasResponse`. Stale `expected_revision` → 409 `CONFLICT`. Writes disabled → 403 `READ_ONLY`. Bad agent/model/section/length → 422 `VALIDATION_ERROR`. An empty override resets that agent. |
| 2 | `DELETE /api/v1/agents/{agent}?expected_revision=N` | Reset one agent. |
| 2 | `DELETE /api/v1/agents?expected_revision=N` | Reset all. |
| 3 | `GET /api/v1/agents/history` | `{current_revision, revisions: RevisionInfo[]}`, newest first, max 50. |
| 3 | `GET /api/v1/agents/history/{revision}` | `RevisionInfo` + its `AgentConfigDocument`. Unknown → 404. |
| 3 | `POST /api/v1/agents/revert` | Body `{revision, expected_revision}` → new `AgentCanvasResponse`. |

Register the static `history` and `revert` paths **before** `/{agent}`. Add `CONFLICT` and
`READ_ONLY` to `ErrorCode` in `contracts/errors.py` (Phase 2).

**Store** (`agentconfig/store.py`, Phase 2) — pure persistence, validates nothing:

```python
class StaleRevision(Exception): ...
class AgentConfigStore:
    def __init__(self, db_path: Path | None = None) -> None      # explicit arg wins, else settings
    def current(self) -> tuple[int, AgentConfigDocument]         # (0, empty) when nothing saved
    def save(self, document: AgentConfigDocument, expected_revision: int,
             action: str, agents_changed: list[str]) -> int      # raises StaleRevision
    def history(self, limit: int = 50) -> list[RevisionInfo]     # Phase 3
    def get(self, revision: int) -> AgentConfigDocument | None   # Phase 3
    def close(self) -> None
```

Table `revisions(revision INTEGER PRIMARY KEY, created_at TEXT, action TEXT, agents_changed TEXT,
document TEXT)`; `current()` is the max revision. `save` compares `expected_revision` to the max
inside one transaction.

**Agent layer** (Phase 2):
- `TurnRequest` gains `overrides: Mapping[str, AgentOverride]` (default empty, `MappingProxyType`)
  and `override_for(agent) -> AgentOverride | None`. `TurnRequest.build(..., overrides=None)`.
- `RunContext.model_for` precedence: request `agent_models[agent]` → `overrides[agent].model` →
  `default_model`.
- `AgentSpec` gains three generic fields (the harness may not import `domain/`):
  `prompt_sections: Mapping[str, str]`, `locked_rules: tuple[str, ...]`,
  `compose: Callable[[Mapping[str, str], Sequence[str]], str] | None`.
- `AgentRuntime.run_turn(request, correlation_id, progress=None, *, evaluate=True)` (Phase 4).
- `agents.public` exports `describe_agents(runtime) -> list[AgentNode]` (async) — the API imports
  nothing else from `agents` for this feature.

**Model precedence, end to end:** request `agent_models` → saved override → `OPENAI_MODEL` →
`config/models.toml [defaults].model`. `agent_models` stays in `ChatRequest` for tests and scripts;
the UI stops sending it in Phase 2.

## 4. Global constraints and review focus

### Global constraints
- **Defaults stay byte-identical.** `tests/integration/test_prompt_snapshots.py` pins the strings
  actually sent to the model. Never regenerate a snapshot for this feature; a failure means the
  refactor changed a string.
- **Layering** (`tests/structure/test_layering.py`): the UI calls only the API; the API imports
  only `agents.public` from the agent layer; the harness (`agents/_runtime`) never imports
  `agents/domain`; agents never import `agentconfig` or any store.
- **Environment reads only in `platform/chennai_platform/shared/settings.py`**
  (`test_env_read_only_in_settings`); no host literal, no model name in source (root §4).
- **Function size**: ≤ 60 lines and ≤ 6 parameters (`tests/structure/test_function_size.py`).
  The allowlist only shrinks — do not add entries.
- **Generated files are never hand-edited.** After any contract, route or roster change run
  `make gen`; `make gen-check` must be clean.
- **Never log or echo prompt text** — log agent names, section ids and lengths only, with the
  correlation ID. Exception *types* only in user-visible text (P45).
- **UI look (root rule 12):** palette amber `#ecad0a`, blue `#209dd7`, purple `#753991`, grays; no
  gradients (including CSS `radial-gradient` dot grids — use an SVG `<pattern>` or a plain
  surface), no single-accent-border cards. Amber, red and gray are **reserved for risk and
  limitation badges**; the verdict chip owns purple outline. Canvas state markers use **blue**.
- **Accessibility (UI requirement 9):** zero serious/critical axe violations in both themes, full
  keyboard operation, managed focus, no `window.confirm`; dialogs land focus on Cancel.
- **Never render** a provider key, base URL, tool *result*, or stack trace. Model names and prompt
  text *are* shown on the canvas by design (decision recorded in Phase 1).
- **Baseline first.** About nine tests fail when the stack is down, and single-worker Playwright
  runs can time out. Run the suites before starting and diff against that, not against zero.
- Work on a feature branch off `mvp`; commit per task; do not push or open a PR unless asked.
- After each task: `make lint`, `make typecheck-ui` (UI tasks), `make test-structure`, and the
  task's own tests. Keep `docs/implementation-status.md` current per phase.

### Review focus — failure modes each owning task must test
1. **User text containing `{` or `}`** in an orchestrator section must not raise or alter the
   manifest substitution (the manifest is formatted into the locked part only). → T2.3
2. **A saved model later removed from `[selectable].models`** falls back to the default instead of
   failing turns; the canvas shows it as invalid. → T2.4
3. **Two people saving at once**: the second gets 409, keeps the draft on screen, and can retry
   against the reloaded config. → T2.4 (API), T2.5 (UI)
4. **Store unreadable or its JSON corrupt**: turns still answer on code defaults,
   `store_available=false`, the canvas shows a banner; a save returns an error. → T2.4
5. **Whitespace-only, over-length, unknown-section or control-character input** is rejected with
   422; a section equal to its default is stored as "not overridden". → T2.4
6. **Every routed specialist disabled** (Phase 4): the answer is an honest limitation, never a
   fabricated figure and never a crash. → T4.2

---

## 5. Phase 1 — read-only canvas

No behaviour change to any answer. The Models pane is untouched.

### T1.1 Contract models
**Files:** create `platform/chennai_platform/contracts/agent_config.py`; modify
`contracts/__init__.py`, `scripts/gen_artifacts.py` (`render_chat_schema` models list: add
`AgentCanvasResponse` as `"serialization"`); test `tests/contract/test_agent_config_contract.py`.
Read [platform/CLAUDE.md](platform/CLAUDE.md) first.
- [x] Write tests: `AgentOverride()` dumps with every field `None`; `AgentCanvasResponse`
      round-trips; `AgentNode.kind` rejects an unknown value.
- [x] Add every model in §3 except `AgentConfigUpdate`, `AgentConfigStamp`, `RevisionInfo` (later
      phases). Field descriptions follow the house style in `contracts/chat.py`.
- [x] `make gen` → `chat.schema.json` and `contract.generated.ts` now carry the new types;
      `tests/contract/test_generated_artifacts.py` passes.

### T1.2 Prompts as parts (byte-identical refactor)
**Files:** modify `agents/domain/persona.py`, the six `agents/*/agent.py`,
`agents/_runtime/spec.py`, `agents/orchestrator/prompts.py`, `agents/orchestrator/conversation.py`,
`tests/structure/test_prompts.py`; test `tests/integration/test_prompt_parts.py`.
Read [agents/CLAUDE.md](agents/CLAUDE.md) first.

**Interfaces produced:**
```python
# agents/domain/persona.py
@dataclass(frozen=True)
class PromptParts:
    role: str; goal: str; constraints: tuple[str, ...]; out_of_scope: str

SECTION_LIMITS: Final = {"role": 200, "goal": 900, "out_of_scope": 300}
MAX_EXTRA_INSTRUCTIONS: Final = 5
EXTRA_INSTRUCTION_CHARS: Final = 240

def compose_parts(parts: PromptParts, sections: Mapping[str, str] | None = None,
                  extra: Sequence[str] = ()) -> str
def locked_rules(parts: PromptParts) -> tuple[str, ...]
    # (GROUNDING_RULE, READ_ONLY_RULE, *parts.constraints, FORMAT_RULE, GREETING_RULE)
```
`compose_parts` builds on the existing `compose_prompt`; added instructions go **after the
per-agent constraints and before `FORMAT_RULE`**, so with none the output is today's bytes.
`credit_risk_spec(..., prompt_parts=PARTS)` fills `system_prompt`, `prompt_sections`
(`{"role", "goal", "out_of_scope"}`), `locked_rules` and `compose` on the spec. Each specialist
becomes `PARTS = PromptParts(...)`, `SYSTEM_PROMPT = compose_parts(PARTS)`.

```python
# agents/orchestrator/prompts.py — each prompt = editable head + locked rules, same bytes as today
CONVERSATION_PERSONA   # "You are ChennAI, the orchestrating assistant … only when a question needs live data. "
CONVERSATION_RULES     # "This turn is conversational … Never refuse bluntly.\n\nYour capabilities (…):\n{manifest}"
SYNTHESIS_STYLE        # "You are ChennAI's orchestrator, writing the single answer … when it helps. "
SYNTHESIS_RULES        # "Use every figure EXACTLY as written … " + KNOWLEDGE_GROUNDING_RULE + " " + NO_PROVENANCE_LIST
ENRICH_STYLE           # "You are ChennAI's orchestrator. A specialist has already written … Atlatica context. "
ENRICH_RULES           # "Preserve every figure … unchanged. " + KNOWLEDGE_GROUNDING_RULE + " " + NO_PROVENANCE_LIST + " Return ONLY …"
CONVERSATION_SYSTEM = CONVERSATION_PERSONA + CONVERSATION_RULES     # unchanged names stay exported
SYNTHESIS_SYSTEM    = SYNTHESIS_STYLE + SYNTHESIS_RULES
ENRICH_SINGLE_SYSTEM = ENRICH_STYLE + ENRICH_RULES
ORCHESTRATOR_SECTION_LIMITS: Final = {"conversation": 600, "synthesis": 600, "enrich": 500}
```
Split exactly at the sentence boundaries shown; the trailing space belongs to the head.
`conversation._system_prompt` becomes `persona + CONVERSATION_RULES.format(manifest=manifest)` so
user text is never passed through `.format` (review focus 1).

- [x] Write `test_prompt_parts.py`: for all six specialists `compose_parts(module.PARTS) ==
      module.SYSTEM_PROMPT` and equals `build_spec().system_prompt`; `compose_parts` with one extra
      instruction contains it as a `- ` line before `FORMAT_RULE`; the three orchestrator
      head+rules concatenations equal the exported `*_SYSTEM` constants; `CONVERSATION_PERSONA`
      contains no `{`.
- [x] Implement. `AgentSpec` new fields default to empty mapping / `()` / `None`.
- [x] `tests/structure/test_prompts.py`: `CONVERSATION_SYSTEM` is now built from two names, so the
      static fold sees nothing — add it to `_COMPOSED_CONSTANTS`. Read
      `test_prompt_scan_finds_the_prompts` and keep it green without loosening a limit.
- [x] Run `pytest tests/integration/test_prompt_snapshots.py tests/structure -q` — all pass with
      **no snapshot regenerated**.

### T1.3 Describe the agents
**Files:** create `agents/canvas.py`; modify `agents/public.py` (export `describe_agents`); test
`tests/integration/test_agent_canvas_describe.py`.

`async def describe_agents(runtime: AgentRuntime) -> list[AgentNode]` returns, in order:
orchestrator, the six specialists in `roster.ROSTER` order, evaluator.
- **Specialist:** label/purpose/keywords from `roster`; sections from `spec.prompt_sections` with
  `SECTION_LIMITS`; `locked_rules` from the spec; `max_extra_instructions=5`; `max_iters` from the
  spec; `timeout_seconds=settings.timeouts.specialist`; tools = `gateway.list_tools(name)` filtered
  to `spec.gateway_tool_names` (`kind="gateway"`, with `source_system` and the description's first
  sentence) plus `resolve_counterparty` and `calculate` (`kind="runtime"`). Gateway unreachable →
  names only from `spec.gateway_tool_names`, never an error.
- **Orchestrator:** sections `conversation`, `synthesis`, `enrich` (editable) and `router`
  (`editable=False`, text `ROUTER_SYSTEM`); `locked_rules` = the three `*_RULES` strings; tools =
  the Atlatica tools defined in `agents/orchestrator/knowledge_tools.py` (`kind="knowledge"`).
- **Evaluator:** only when `runtime.evaluator` is set, else a node with `default_model=None` and
  purpose "not configured". One view-only section holding the evaluator's system prompt,
  `model_editable=False`, `timeout_seconds=settings.timeouts.evaluator`, no tools. The prompt is
  the private `_SYSTEM` in `agents/evaluator/evaluator.py`, and `from x import _name` across
  modules fails `test_no_private_cross_imports` — add a public `system_prompt() -> str` there,
  exported from `agents.evaluator`, and leave `_SYSTEM` (and its snapshot accessor) as it is.
- **Orchestrator tools:** read names and descriptions from the tool descriptors in
  `knowledge_tools.py` (`atlatica_search_concepts`, `atlatica_get_concept`, `atlatica_get_lineage`,
  `atlatica_data_quality_anomalies`) through a public accessor, not a private name.
- `default_model` = `runtime.model` for orchestrator and specialists; `model_editable=True` for them.

- [x] Tests with `tests/_helpers.make_runtime` and a fake gateway: eight nodes in order; a
      specialist's gateway tool names equal `build_spec().gateway_tool_names`; a raising gateway
      still yields names; evaluator node is view-only; no node text contains a key or base URL.
- [x] Implement; keep `agents.public.__all__` sorted.

### T1.4 `GET /api/v1/agents`
**Files:** create `interfaces/api/api_app/routes/agents.py`; modify `api_app/main.py` (router
list); test `tests/integration/test_api_agents.py`. Read [interfaces/CLAUDE.md](interfaces/CLAUDE.md).
- [x] Tests (`tests/_helpers.api_client`): 200 with eight nodes, `revision == 0`,
      `writable is False`, `store_available is True`, `selectable_models == sorted(allowed_models())`,
      a correlation ID echoed in the header; unconfigured app → 503 with the error envelope.
- [x] Implement using `get_state_or_none`, `correlation_id_of`, `error_response`. In this phase
      `revision=0`, `writable=False` and `store_available=True` are constants; T2.4 makes them real.
- [x] `make gen` (the route appears in the generated REST surface) and `make gen-check`.

### T1.5 UI data layer
**Files:** modify `interfaces/analyst-ui/src/types.ts` (re-export the generated canvas types),
`src/api.ts`; create `src/hooks/useAgentCanvas.ts`; tests `src/api.test.ts`,
`src/hooks/useAgentCanvas.test.ts`.
- `fetchAgentCanvas(): Promise<AgentCanvasResponse>` — throws an `Error` with the envelope's
  message on a non-200, never a raw payload.
- `useAgentCanvas()` → `{ canvas, status: "loading" | "ready" | "error", error, reload }`.
- [x] Tests first (mock `fetch`): success, 503, network failure. Then implement.

### T1.6 The canvas UI
**Files:** create under `interfaces/analyst-ui/src/components/canvas/`: `AgentCanvas.tsx` (overlay
shell), `CanvasTree.tsx` (layout + connectors), `AgentNodeCard.tsx`, `AgentInspector.tsx` (tabs),
`PromptView.tsx`, `ToolList.tsx`, `canvas.css`, and a `*.test.tsx` beside each component that has
behaviour; modify `components/TopBar.tsx`, `App.tsx`.

Layout and look:
```
┌ Agent Canvas ─────────────────────────────────────────────── × ┐
│            ┌──────────────┐        ┌ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┐      │ ┌ Inspector ───────────┐
│            │ Orchestrator │─ ─audits─ Grounding evaluator      │ │ LimMon Limits        │
│            └──────┬───────┘        └ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┘      │ │ Model│Prompt│Tools│… │
│  ┌────────┬───────┼───────┬──────────┬──────────┐             │ │ …                    │
│ NSE/Stress LimMon JIRA Capital&RWA GSST/HVAR Release Notes     │ └──────────────────────┘
└────────────────────────────────────────────────────────────────┘
```
- Reuse the shared modal chrome (`.arch-overlay` / `.arch-modal` / `.arch-head`) and
  `useFocusTrap`; Escape closes; focus returns to the top-bar button.
- **Node card:** label, a kind tag, the model in the mono font, "N tools". Selected = blue 1.5px
  outline on all four sides. The evaluator card has a dashed border.
- **Connectors:** one SVG layer measured from the DOM, orthogonal elbows from the orchestrator to
  each specialist, and a dashed link labelled "audits" to the evaluator. Follow
  `SystemArchitecture.tsx`: `useLayoutEffect`, `ResizeObserver` guarded for jsdom, recompute on
  resize and after fonts settle, `aria-hidden`.
- **Structure for assistive tech:** nested `<ul aria-label="Agent hierarchy">`; each node is a
  `<button aria-pressed>` whose accessible name is "{label}, {kind}, model {model}".
- **Inspector tabs** (ARIA tabs model copied from `AboutHub.tsx`): **Model** (default model, the
  selectable list, a "view only" note on the evaluator) · **Prompt** (each section in its own
  labelled block, then "Platform guardrails — always applied" listing `locked_rules`) · **Tools**
  (grouped by `kind`, then `source_system`; name, description; header "Read-only: tool access is
  fixed by the platform") · **Settings** (keywords, max tool iterations, timeout — all read-only).
- Width ≥ 1100px: tree left, 420px inspector right. Narrower: inspector stacks below the tree.
- Top bar: add an **Agent Canvas** button between "About ChennAI" and "Models"
  (`aria-haspopup="dialog"`).
- Loading and error states: a neutral "Loading agents…" and "The agent configuration is
  unavailable." with a Retry button — never a blank modal.

- [x] vitest: renders eight nodes from a fixture; clicking a node shows its inspector; arrow keys
      move between tabs; Tools tab lists a fixture tool; the evaluator's Model tab says view only;
      error state shows Retry; no text matching `/sk-|api[_-]?key|base_url/i` is rendered.
- [x] Implement. `make typecheck-ui && make ui-test`.

### T1.7 Browser checks and records
**Files:** create `interfaces/analyst-ui/e2e/agent-canvas.spec.ts`; modify `interfaces/CLAUDE.md`,
`agents/CLAUDE.md`, `docs/architecture/decisions.md`, `docs/implementation-status.md`.
- [x] Playwright (import `test` from `./fixtures`): open the canvas from the top bar; eight nodes
      visible; select LimMon → Tools tab lists a `limits.` tool; keyboard-only open → select →
      switch tab → Escape, focus back on the button; axe clean in both themes; zero console errors.
- [x] Record the decision with the [`/adr`](.claude/skills/adr/SKILL.md) procedure (next free
      number; `P79` at the time of writing): the read-only canvas, `GET /api/v1/agents`, prompts
      held as parts with locked rules, and that **the API now shows each agent's answering model
      and prompt text** — which supersedes P59's "not the answering default / answering models
      remain redacted" for the API payload only (logs and `Config.__repr__` stay redacted).
- [x] Update `interfaces/CLAUDE.md` (API route list, a UI requirement for the canvas) and
      `agents/CLAUDE.md` (prompt parts, `agents/canvas.py`). `make gen`, `make gen-check`.
- [x] Phase gate: `make lint && make test && make ui-test && make typecheck-ui` (`make test` runs
      the contract, structure, integration and evaluation suites — compare with the baseline),
      then the new Playwright spec against the running stack.

---

## 6. Phase 2 — saved editing

### T2.1 The `agentconfig/` store component
**Files:** create `agentconfig/__init__.py`, `agentconfig/store.py`, `agentconfig/__main__.py`,
`agentconfig/CLAUDE.md`; modify `config/services.toml`, `platform/chennai_platform/shared/settings.py`,
`tests/conftest.py`, `tests/contract/test_settings.py`, root `CLAUDE.md`, `Makefile`; test
`tests/integration/test_agent_config_store.py`. Read [memory/CLAUDE.md](memory/CLAUDE.md) — this
component mirrors it.
- `config/services.toml`: `[paths] agent_config_db = "agentconfig/_data/agent_config.db"` and
  `[runtime] agent_config_writable = true`. `Settings` gains `agent_config_db: Path` (env
  `AGENT_CONFIG_DB`) and `agent_config_writable: bool` (env `AGENT_CONFIG_WRITABLE`). `*.db` is
  already git-ignored.
- `AgentConfigStore` per §3, on `libsql_client.create_client_sync(url=f"file:{path}")`. `close()`
  matters: the sync client keeps a background thread.
- `python -m agentconfig reset` appends a `reset_all` revision (works while the stack runs);
  `make agent-config-reset` wraps it.
- `tests/conftest.py`: an **autouse** fixture sets `AGENT_CONFIG_DB` to a per-test `tmp_path`
  file, so no test ever reads a developer's saved edits.
- [ ] Tests: empty store → `(0, empty)`; save → revision 1 and `current()` returns it; stale
      `expected_revision` raises `StaleRevision` and writes nothing; explicit `db_path` beats the
      env var; a corrupt `document` row makes `current()` raise (the API handles it in T2.4);
      `close()` then process exit does not hang.
- [ ] Implement; add both env names to the list in `tests/contract/test_settings.py`.
- [ ] `agentconfig/CLAUDE.md` (≤ 60 lines, breadcrumb first line as in `memory/CLAUDE.md`): pure
      store, no validation, no LLM, no imports from `agents`/`interfaces`; append-only revisions.
- [ ] Root `CLAUDE.md`: add the §2 index row; amend §1's component list and §3 rule 9 (the third
      private libSQL database).

### T2.2 Contract additions
**Files:** modify `contracts/agent_config.py`, `contracts/chat.py`, `contracts/errors.py`,
`contracts/__init__.py`, `scripts/gen_artifacts.py`; extend `tests/contract/test_agent_config_contract.py`.
- [ ] Add `AgentConfigUpdate`, `AgentConfigStamp`; `ChatResponse.agent_config:
      Optional[AgentConfigStamp] = None`; `ErrorCode.CONFLICT`, `ErrorCode.READ_ONLY`.
- [ ] Add `AgentConfigUpdate` (`"validation"`) to `render_chat_schema`; `make gen`.
- [ ] Tests: `ChatResponse` without the field still validates (old fixtures unaffected);
      `AgentConfigUpdate` requires `expected_revision`.

### T2.3 Agents honour overrides
**Files:** modify `agents/_runtime/context.py`, `agents/_runtime/harness.py`,
`agents/orchestrator/prompts.py`, `conversation.py`, `synthesis.py`, `orchestrator.py`; tests
`tests/integration/test_agent_overrides.py`, extend `tests/integration/test_run_context.py`.
- `TurnRequest.overrides` + `override_for`; `with_resolved` must carry it through.
- `RunContext.model_for` precedence per §3.
- Harness `_build_messages`: with a prompt override and `spec.compose` set, the base prompt is
  `spec.compose({**spec.prompt_sections, **override.sections}, override.extra_instructions)`;
  otherwise `spec.system_prompt`. `REPORTING DATES`, the resolved-entities note and the memory
  block are appended after it exactly as today.
- `prompts.py`: `conversation_persona(o)`, `synthesis_system(o)`, `enrich_system(o)` — each returns
  the override's section text (stripped, plus one trailing space) + the locked rules, or the
  default. `conversation.py`, `synthesis.synthesize` and `synthesis.enrich_single` take the
  resolved system string from their callers, which pass `request.override_for("orchestrator")`.
  The router keeps `ROUTER_SYSTEM`.
- [ ] Tests with a recording LLM double (see `_RecordingLLM` in `test_prompt_snapshots.py`):
      no override → the sent system prompt is byte-equal to today's; a `goal` override appears in
      the sent prompt and every locked rule is still present; an extra instruction is a `- ` line;
      a saved model is used, and a request `agent_models` entry beats it; an orchestrator
      `conversation` override containing `{not_a_field}` produces a reply without raising and the
      manifest is still substituted; a specialist override does not leak into another specialist.
- [ ] **Added 2026-11-15 (P80 review): lock a no-advice sentence into `SYNTHESIS_RULES` and
      `ENRICH_RULES` before their heads become editable.** Neither carries one today, and
      `READ_ONLY_RULE` reaches only the specialists. This is a deliberate prompt change and the
      stated exception to §4's no-regenerate rule: regenerate exactly those two snapshots, run
      `make eval`, and make one live turn. Strike this item if the user decides against it.
- [ ] Implement. `pytest tests/integration/test_prompt_snapshots.py -q` still passes untouched
      (apart from the two snapshots the item above regenerates).

### T2.4 API: load, validate, save, stamp
**Files:** create `interfaces/api/api_app/agent_config.py`; modify `deps.py` (`AppState.agent_config:
AgentConfigStore | None`, built in `build_state`, closed in `_close`), `chat_service.py`,
`response.py`, `routes/agents.py`; tests `tests/integration/test_api_agents.py`,
`tests/integration/test_api_agent_overrides.py`.

```python
# api_app/agent_config.py
@dataclass(frozen=True)
class Snapshot:
    revision: int; document: AgentConfigDocument; available: bool

def load_snapshot(state: AppState, correlation_id: str) -> Snapshot
    # store missing/raising/corrupt -> Snapshot(0, empty, available=False); logs the exception type
def effective_overrides(snapshot: Snapshot) -> dict[str, AgentOverride]
    # drops a model outside allowed_models(); never raises
def validate_override(node: AgentNode, override: AgentOverride) -> AgentOverride
    # raises AgentConfigError (-> 422): unknown section id, non-editable section, over max_chars,
    # more than max_extra_instructions, control characters other than "\n", model not allowed,
    # a field the node's kind does not accept. Normalises: strip; a section equal to its default or
    # empty is dropped; specialists' sections have whitespace runs collapsed to one space.
def stamp(snapshot: Snapshot, result: AgentResult) -> AgentConfigStamp | None
    # edited_agents = agents with a non-empty override among {"orchestrator"} ∪ agents_consulted;
    # None when that set is empty (and, in Phase 4, the evaluator is not disabled)
```
- `handle_chat`: `snapshot = load_snapshot(...)` once at the start of the turn (a save during the
  turn applies from the next one); pass `effective_overrides(snapshot)` into `TurnRequest.build`;
  `result_to_chat(result, agent_config=stamp(snapshot, result))`. Log the revision with the
  correlation ID.
- `GET /api/v1/agents` now fills `revision`, `writable=settings.agent_config_writable`,
  `store_available`, and each node's `override` and `modified`.
- `PUT` / `DELETE`: check `writable` (403 `READ_ONLY`), validate against the node from
  `describe_agents`, write through the store, map `StaleRevision` → 409 `CONFLICT`, store failure →
  503 `UPSTREAM_UNAVAILABLE`. The evaluator accepts no fields in this phase. Return the fresh canvas.
- Do **not** add the store to `/ready`: an unreadable store degrades to defaults and must not mark
  the API not-ready.
- `tests/_helpers.py::api_client` builds `AppState` by hand: give it an `agent_config=None`
  parameter. `AppState.agent_config is None` means "no store" → `Snapshot(0, empty, False)`.
- [ ] Tests: review-focus cases 2, 3, 4 and 5 (each as its own test); save → next `/chat`
      turn's recorded system prompt carries the edit and the response carries `agent_config`
      with the revision and the right `edited_agents`; a turn with no relevant edits has
      `agent_config is None`; reset one / reset all; `writable=false` → 403 and GET says so; PUT to
      `evaluator` or to an unknown agent → 422; the response never contains prompt text in an
      error message.
- [ ] Implement. `make gen` (new routes), `make gen-check`.

### T2.5 UI: editing, and retiring the Models pane
**Files:** modify `src/api.ts`, `src/hooks/useAgentCanvas.ts`, `components/canvas/*`,
`components/TopBar.tsx`, `App.tsx`, `src/hooks/useChatStream.ts`, `src/types.ts`; create
`components/canvas/PromptEditor.tsx`, `ModelPicker.tsx`, `SaveBar.tsx`, `ConfirmDialog.tsx` (or
reuse the chrome of `ClearAllDialog.tsx`); delete `components/ModelPane.tsx` and its test; update
`e2e/phase3.spec.ts`, `e2e/a11y.spec.ts`, `e2e/keyboard.spec.ts`.
- `api.ts`: `saveAgentOverride(agent, override, expectedRevision)`, `resetAgent(agent, rev)`,
  `resetAllAgents(rev)` — each resolves to the new canvas or throws a typed error carrying the
  HTTP status (409 must be distinguishable).
- Hook: holds an in-memory **draft** per agent (no browser storage — nothing new in `storage.ts`);
  `dirty` per node; `save`, `discard`, `reset`, `resetAll`.
- **Model tab:** a radiogroup of `selectable_models` (the `ModelPane` toggle markup), with
  "Default" marked. **Prompt tab:** one `<textarea>` per editable section with a live
  `used / max_chars` counter and a per-section "Restore default" link; a list editor for added
  instructions (add, remove, max 5); locked guardrails listed below, visibly not editable.
- **Save bar** at the foot of the inspector while dirty: "Save for everyone" (primary) and
  "Discard". Save opens a confirm dialog — "This changes how {label} answers for every user."
  — focus on Cancel. Reset and Reset all use the same dialog.
- **409:** keep the draft, reload the canvas, show "Someone else saved first. Review and save
  again." **403 / `writable=false`:** inputs disabled with "Editing is switched off for this
  deployment." **`store_available=false`:** a banner — "Saved configuration is unavailable; agents
  are running on their defaults."
- **Node markers:** a blue dot + "Edited" on a modified node; "Unsaved" while dirty. Closing the
  canvas with unsaved drafts asks for confirmation.
- Remove the Models button, `ModelPane`, `agentModels` state and the `agent_models` request field
  from the UI (`useChatStream`, `api.ts`); drop `ALLOWED_MODELS` / `DEFAULT_MODEL` / `AgentModel`
  from `types.ts`. `New chat` no longer resets models.
- [ ] vitest: editing marks dirty and enables Save; counter blocks over-limit; Save sends the
      sparse override and the current revision; 409 keeps the draft; Discard restores; read-only
      mode disables inputs; closing with a draft prompts.
- [ ] Rewrite the model-pane steps in the three e2e specs to drive the canvas; implement.

### T2.6 The answer marker
**Files:** create `components/ConfigStamp.tsx` (+ test); modify `components/AssistantBubble.tsx`.
- When `response.agent_config` is non-null, show a **blue-outline chip** under the answer:
  "Custom agent configuration · rev {n}", with the edited agents' labels in its accessible
  description. It renders on conversational answers too (which have no provenance block), never
  names a model, and is not amber, red, gray or purple.
- [ ] vitest: renders with a stamp, absent without one, lists agent labels.

### T2.7 Acceptance hygiene and records
**Files:** modify `scripts/live_smoke.py`, `tests/CLAUDE.md`, `interfaces/CLAUDE.md`,
`agents/CLAUDE.md`, `platform/CLAUDE.md`, `docs/CLAUDE.md` (governance: the canvas write is a
user-initiated configuration change, not an agent write and not business data),
`docs/architecture/decisions.md`, `docs/implementation-status.md`; extend `e2e/agent-canvas.spec.ts`.
- [ ] `live_smoke.py` reads `GET /api/v1/agents` first, prints the revision, and **fails fast when
      any node is modified** unless `--allow-agent-config` is passed; the acceptance report states
      the revision beside the model actually used.
- [ ] `tests/CLAUDE.md`: add "reset the agent configuration (`make agent-config-reset`)" to the
      acceptance checklist before the live tiers.
- [ ] Playwright: edit LimMon's goal → confirm → node shows "Edited" → ask a LimMon question →
      the answer carries the chip → Reset → chip gone on the next answer. The spec resets the
      config in `beforeEach` and `afterEach` through the API. axe clean with the editor open.
- [ ] Decision record (next number): the store and its ownership; root rule 9 amended; server-wide
      saved edits **supersede P29's** session-scoped selection and reset-on-New-chat; model choice
      gains a runtime home bounded by P61's committed allowlist; the no-auth exposure and the
      read-only switch; the narrative-wording risk from §1; UI requirement 8 rewritten.
- [ ] Phase gate: everything in the Phase 1 gate, plus `make eval`, one live turn with an edited
      prompt through the configured model (`make gate` after a reset; then one manual edited turn),
      and the full Playwright suite.

---

## 7. Phase 3 — revision history and revert

### T3.1 Store, contract and API
**Files:** modify `agentconfig/store.py`, `contracts/agent_config.py`, `routes/agents.py`,
`scripts/gen_artifacts.py`; tests extend `test_agent_config_store.py`, `test_api_agents.py`.
- Contracts: `RevisionInfo`, `AgentConfigHistoryResponse {current_revision, revisions,
  correlation_id}`, `AgentConfigRevisionResponse {info, document, correlation_id}`,
  `AgentConfigRevertRequest {revision, expected_revision}`.
- Revert validates the old document against today's nodes (a section or model that no longer
  exists is dropped, and the response says which agents were adjusted), then saves it as a new
  revision with `action="revert"`.
- [ ] Tests: history is newest-first and capped at 50; `agents_changed` is correct for save, reset
      and revert; revert of revision N yields a document equal to N's (after validation) at a new
      revision number; unknown revision → 404; stale `expected_revision` → 409; revert when
      `writable=false` → 403.
- [ ] Implement; `make gen`.

### T3.2 History in the canvas
**Files:** create `components/canvas/HistoryPanel.tsx` (+ test); modify `AgentCanvas.tsx`,
`api.ts`, `useAgentCanvas.ts`; extend `e2e/agent-canvas.spec.ts`.
- A **History** button in the canvas header opens a panel in place of the inspector: a list of
  revisions — "Rev 7 · 15 Nov 2026 14:02 · Saved · LimMon Limits" — the current one marked.
  Selecting one shows, per changed agent, the fields that differ from the current config (old
  text and current text in two labelled blocks; no diff library). "Revert to this revision" opens
  the confirm dialog. There is no author column: the platform has no auth.
- [ ] vitest: list renders, selection shows differences, revert calls the API with the current
      revision, empty history says "No saved changes yet."
- [ ] Playwright: two saves → History lists both → revert to the first → the node shows the
      first edit. axe clean.
- [ ] Decision record + status entry; update `interfaces/CLAUDE.md`. Phase gate as Phase 2's.

---

## 8. Phase 4 — extra settings

### T4.1 Max tool iterations (specialists)
**Files:** modify `api_app/agent_config.py` (accept `max_iters` 1–8 on specialists only),
`agents/_runtime/harness.py` (`_run_data_loop` uses `override.max_iters or spec.max_iters`); tests
extend `test_agent_overrides.py`, `test_api_agent_overrides.py`.
- [ ] Tests: an override of 1 stops the data loop after one model round (count the double's
      calls); 0 and 9 → 422; narration's own iteration bound is unaffected. Implement.

### T4.2 Specialist on/off
**Files:** modify `api_app/agent_config.py` (accept `enabled` on specialists; reject on the
orchestrator), `agents/orchestrator/fanout.py`; tests `tests/integration/test_disabled_specialist.py`.
- In `run_specialists`, a routed specialist whose override has `enabled is False` is not run: it
  yields a placeholder like `failed_specialist` — `status=FAILED`, zero claims, limitation
  "The {label} specialist is switched off in the agent configuration, so its part of this answer
  is missing." Emit `agent_started` then `agent_finished(FAILED)` so the progress contract holds.
  Routing and the router prompt are untouched (snapshots stay green).
- [ ] Tests: one of two routed specialists disabled → `PARTIAL`, the other's claims intact, the
      limitation present; the only routed specialist disabled → no claims, an `error_state` with
      the limitation, no fabricated figure (review focus 6); the disabled specialist's `answer` is
      never awaited; the ledger has no entry for it. Implement.

### T4.3 Evaluator on/off
**Files:** modify `api_app/agent_config.py` (the `evaluator` node accepts only `enabled`),
`chat_service.py`, `agents/public.py` (`run_turn(..., evaluate=True)` passes `evaluator=None` when
false); tests extend `test_api_agent_overrides.py`.
- `stamp` sets `evaluator_disabled=True` and returns a stamp even when no agent is edited.
- [ ] Tests: disabled → `evaluation is None`, no `evaluating` stage in the SSE stream, stamp says
      so; enabled again → verdict returns. Implement.

### T4.4 UI and records
**Files:** modify `components/canvas/AgentInspector.tsx` (Settings tab becomes editable where the
node allows), `AgentNodeCard.tsx`, `ConfigStamp.tsx`; extend tests and `e2e/agent-canvas.spec.ts`.
- **Settings tab:** a number stepper for max tool iterations (1–8, default shown); an
  "Enabled" switch (`role="switch"`) on specialists and the evaluator, with the consequence stated
  beside it ("Questions that need this specialist will report it as unavailable." / "Answers will
  carry no independent grounding check."). Keywords and timeouts stay read-only.
- **Node card when off:** dashed border, muted text and an "Off" tag — not a gray badge.
- **Chip:** appends "· grounding check off" when `evaluator_disabled`.
- [ ] vitest + Playwright: switch a specialist off → ask its question → limitation shown, no
      figure; switch the evaluator off → no verdict chip, config chip says so; reset all restores
      both. axe clean.
- [ ] Decision record: the three settings, why temperature stays out (P50), and that the
      capability manifest still lists a switched-off specialist (**not built** — recorded, so it is
      not mistaken for an oversight). Update `agents/CLAUDE.md`, `interfaces/CLAUDE.md`, status.

---

## 9. Final acceptance

Run the checklist in [tests/CLAUDE.md](tests/CLAUDE.md) end to end **on an empty agent
configuration** (`make agent-config-reset`), with real calls through the configured model. Then,
separately, exercise one edited-prompt turn and one switched-off-specialist turn live. The report
must distinguish checks that passed, live-model calls actually made (naming the model and the
config revision), browser flows actually run, and known external blockers. Do not report
completion while any required check has not run or has failed.
