# interfaces/ — Public API & Chat Web Application
> Component of **ChennAI** · map: [root CLAUDE.md](../CLAUDE.md) · records: [decisions](../docs/architecture/decisions.md) · [status](../docs/implementation-status.md)

## What it is
The two user-facing surfaces:

- **`api/`** — the public ChennAI query API (FastAPI, port **8400**). A thin transport/validation
  layer: it accepts a chat turn, invokes the [orchestrator](../agents/CLAUDE.md), and returns the
  structured grounded response. No agent logic, no direct tool/LLM/service access.
- **`analyst-ui/`** — the polished, browser-based, ChatGPT-style chat application (React +
  TypeScript, Vite dev server port **5173**). **The primary end-user product of the platform.** No business
  logic — it presents API payloads.

Strict layering (root rule 2): the UI calls **only** the public API; the API invokes **only** the
orchestrator, and imports nothing from `agents` but **`agents.public`** (T5.6, P70): one
`AgentRuntime` per process holds every agent-side client, and `/ready` probes its gateway client
rather than building one. Neither touches services, datastores, MCP tools, or LLM providers.

`api/api_app/main.py` is wiring only and nothing imports it; state is an `AppState` on `app.state`,
one turn is `chat_service.handle_chat`. Module map and test seeding: **P71**.

## Binding rules

### API
- `POST /api/v1/chat` — request `{message, conversation_id?, history?, agent_models?}`; response per
  the chat contract: `message_markdown`, structured `provenance[]` (per claim: `source_system`,
  `tool`, `as_of_date`, `data_quality`), `source_systems`, `tools_used`, `as_of_date`,
  `data_quality`, `correlation_id`, `warnings[]`, `limitations[]`, `error_state?`, plus the P58
  audit: `tool_calls[]` (the complete code-recorded ledger, arguments included),
  `agents_consulted[]`, and an advisory `evaluation?`. Plus `conversation_cost?` (P86): the
  conversation's running API cost `{total_usd, complete, by_model[]}`. `handle_chat` meters the whole
  turn and, in a `finally` that also runs when a Stop cancels it, adds the turn to the memory
  store's total; null when memory is unavailable, never a partial figure posing as the total. **`tools_used` stays claim-derived** —
  "tools that grounded a claim" — so neither field has to lie to serve the other.
- `POST /api/v1/chat/stream` — SSE, emitting the ordered progress events (…`synthesizing` →
  `evaluating` → `final`) then the final payload.
  Non-streaming `/chat` remains the **honest fallback**, never a fake progress animation. The SSE
  endpoint uses `asyncio.Queue` + `create_task` and **cancels the orchestrator on client disconnect**
  (P45).
- `DELETE /api/v1/conversations/{conversation_id}` — purges that conversation's
  [memory/](../memory/CLAUDE.md) graph and returns `ConversationDeleteResponse`
  `{conversation_id, deleted, nodes_removed, correlation_id}` (P49). **Idempotent**: an unknown id is
  `deleted=true, nodes_removed=0`, never `NOT_FOUND` — the UI calls this fire-and-forget after it has
  already dropped the conversation locally, so this route is **never an error surface for the UI**. A
  store failure is logged by exception type and returned as `deleted=false` at 200, per the
  memory-failure rule below. Only a malformed id is `VALIDATION_ERROR`.
- `GET /api/v1/agents` — the Agent Canvas (P80): `AgentCanvasResponse` with the orchestrator, the six
  specialists and the evaluator, each with its model, prompt sections, locked rules, tools,
  settings and saved edits (`override`, `modified`), from `agents.public.describe_agents`, plus the
  configuration `revision`, `writable` and `store_available`. An unconfigured API is 503
  `UPSTREAM_UNAVAILABLE`, a failure building the nodes 500 `INTERNAL_ERROR`.
- `PUT /api/v1/agents/{agent}` (`AgentConfigUpdate`, replaces that agent's whole override),
  `DELETE /api/v1/agents/{agent}?expected_revision=N` and `DELETE /api/v1/agents?expected_revision=N`
  (P81). Validated in `api_app/agent_config.py` against the agent's node; a stale revision is 409
  `CONFLICT`, writes switched off 403 `READ_ONLY`, bad input 422 — never echoing submitted text —
  and an unavailable store 503. A write that changes nothing appends no revision (P84). Each chat turn loads the saved configuration **once**, hands it to
  the agents as `TurnRequest.overrides` (a saved model no longer allowed falls back to the
  default), and stamps the answer with `agent_config` when an edit took part. An unreadable store
  degrades to code defaults and is deliberately **not** a `/ready` check. It shows answering models
  and prompt text by design; never a key, base URL, tool result or stack trace.
- `GET /api/v1/agents/history`, `GET /api/v1/agents/history/{revision}` (unknown → 404) and
  `POST /api/v1/agents/revert`, registered before `/{agent}` (P82): a revert fits the old revision
  to today's agents and appends it under the same 409/403/503 rules.
- **Refuse to return a response missing mandatory provenance fields** — contract validation on the way
  out is this component's grounding duty. Pass orchestrator results through faithfully; never
  synthesize or invent provenance.
- **Never leak.** An orchestrator failure maps to a structured `error_state`/`INTERNAL_ERROR` with the
  correlation ID — **never a stack trace or raw payload** in the response. A malformed request is
  `VALIDATION_ERROR`. A disallowed model in `agent_models` is `VALIDATION_ERROR`: the API enforces the
  `allowed_models()` allowlist (`[selectable].models` in `config/models.toml`) at its boundary (P29, P50, P61), keeping the contract
  transport-neutral.
- A `PARTIAL` result keeps its grounded narrative and reports `data_quality=PARTIAL` with the failed
  domains in `limitations`.
- **Conversation memory** is orchestrated here, not in agents (P16): each turn writes the turn +
  deterministically linked entities + light LLM-extracted facts to [memory/](../memory/CLAUDE.md)
  keyed by `conversation_id`, then passes the compact context into the agent call. Agents stay pure.
  A memory failure must never block or unground an answer.
- No auth, no user sessions, no UI serving — the UI's demo sign-in gate is client-side only and sends
  nothing to the API, so no endpoint here is gated by it (P48).

### UI — look & feel (binding, root rule 12)
Sharp, modern, clean, professional. Palette `#ecad0a` amber, `#209dd7` blue, `#753991` purple, plus
grays. **AVOID generic "AI-generated" tells: no background gradients, no purple backgrounds, no
gradient buttons, no panels/cards with a single accent border down one side.**

### UI — product requirements (binding)
1. Professional responsive chat layout, desktop-first, usable at laptop widths; user and assistant
   messages clearly distinct.
2. Prominent plain-English input, submit control, **Enter-to-submit**, loading state, clear error
   state, and a **"New chat"** action that resets the conversation (fresh `conversation_id`).
3. Assistant responses rendered as readable business content — markdown headings, lists, tables
   (`remark-gfm`), structured risk summaries.
4. **A provenance section on every factual response** — source systems, tools used, as-of date,
   data-quality state, correlation ID. It is **collapsed by default** (P62): expanded it ran taller
   than the answer it grounded. Collapsible is fine; **fully hidden is not** — so the collapsed
   header states a grounding **digest** (`source systems · as-of · data quality`, or `No source
   data`) beside a labelled `Show details` affordance, never a bare caret. It also carries
   the P58 grounding audit: an optional verdict chip and a **"View grounding audit"** button (its own
   control — the header is the collapse toggle — styled as a solid neutral button, P62) opening a
   modal with the agents consulted and every tool call with its arguments, each check labelled
   **verified in code** or **independent model** (P60). The audit **never** renders a tool *result*, the evaluator's
   unparsed response body, or any model/provider name. Its three free-prose fields (`reason`,
   `checks[].detail`, `clarification_suggested`) are the only second-provider text in the
   product and are **length-bounded at render**. The verdict chip is clamped in code to what
   `data_quality`/`limitations`/`agents_consulted` and the failed checks support, so it can never outrank a badge — the verdict chip is **purple outline**, since amber/red/gray
   are bound by rule 5 to risk, and a process signal must not borrow a risk colour. **The label never
   appears without its reasons (P87):** `verdict.ts::readGrounding` returns the label and every
   reason behind it, each with fixed "What to recheck" copy keyed by check name; the audit opens with
   a "Why it is not fully grounded" panel, the evaluator's own prose is labelled "Independent
   model's view", and the chip is a button that opens the audit, titled with its first reason.
5. **Badge semantics:** amber = warning-band utilization, a clear red = hard breach, neutral gray =
   limitation (F1–F5). These must stay in sync with the agents' code-computed severity: the agent
   layer sets `AgentResult.severity` (`agents/domain/thresholds.py::severity_of_claims`) and the API
   passes it through unchanged — it never classifies (P73).
6. A "cannot answer with grounded data" state must **never look like a successful factual answer**.
7. **Never render** raw database records, raw MCP payloads, stack traces, API keys, or internal
   secrets — in the DOM or the console.
8. Streaming render of the SSE progress events, then the answer; multi-conversation sidebar with
   session-scoped history that can **select, rename, delete, and clear all** conversations (delete
   uses an in-row two-step confirm, never `window.confirm`, and also purges the server-side memory
   graph — P49). **Clear all chats** is a pinned sidebar footer control confirming in a modal
   — the `window.confirm` ban and the focus-lands-on-Cancel rule hold there too — that purges every
   conversation through the same idempotent per-conversation `DELETE` (there is no bulk route) and
   leaves **exactly one** fresh conversation, never zero (P62). Model choice is **not** per request
   any more: it is saved per agent, server-wide, in the Agent Canvas (requirement 13; P81
   supersedes P29's session-scoped pane), and the UI never sends `agent_models`.
9. **Accessibility (P34/WS4):** zero serious/critical axe violations, full keyboard operability,
   `aria-live` streaming updates, managed focus — while preserving the brand look. This covers every
   interactive state, including the sign-in gate and the open delete-confirm row.
10. Footer notice: the fictional demo-data disclaimer — on the landing page as well as the chat.
11. Client-side state only; the conversation is in memory plus session-scoped local persistence
    (`localStorage` for conversations + theme, `sessionStorage` for the demo-gate flag).
12. **Demo sign-in gate (P48).** The landing page asks for fixed demo credentials and, on success,
    sets a `sessionStorage` flag and reveals the chat; a "Sign out" control returns to it. It is
    **cosmetic**: entirely client-side, it sends nothing to the API, gates no endpoint, partitions no
    data, and provides zero security. That fact is documented in `README.md` and P48 — the screen
    itself stays bare by product decision: **neither the demo credentials nor an explanatory note is
    rendered**, and tests pin both absences. It must still never *claim* to protect anything. The
    fictional-demo disclaimer of requirement 10 does apply here, as on every screen. Signing out does
    not erase conversations or theme (there is no per-user partition). Theme ownership therefore sits
    **above** the gate so the landing page is theme-correct in both themes.
13. **Agent Canvas (P80).** A top-bar **Agent Canvas** button opens a modal (shared `.arch-*`
    chrome, `useFocusTrap`, Escape closes, focus returns to the button) showing the agent hierarchy
    as a nested `<ul aria-label="Agent hierarchy">` of toggle buttons named "{label}, {kind}, model
    {model}", with connectors as one `aria-hidden` SVG measured from the DOM, and an inspector with
    Model · Prompt · Tools · Settings tabs (the `AboutHub` ARIA tabs model). **Editing (P81):** the
    model (native radios over `selectable_models`), each editable prompt section (a textarea with a
    live `used / max_chars` counter and Restore default) and up to five added instructions; locked
    guardrails are listed as not editable. Drafts live in memory only; a save bar offers Discard and
    "Save for everyone". Save, Reset, Reset all and closing with unsaved drafts all confirm in a
    dialog whose focus lands on Cancel. A 409 keeps the draft and says someone saved first;
    `writable=false` disables every input; `store_available=false` shows a banner. Canvas state
    markers ("Edited", "Unsaved") are **blue**: amber, red and gray stay reserved for risk and
    limitation badges, so kind labels are plain text. An answer produced under saved edits carries a
    blue-outline "Custom agent configuration · rev N" chip naming the edited agents in its
    accessible description and never a model. A **History** view lists revisions (current
    tagged blue) and reverts through the same confirm (P82). Settings edits max tool iterations and
    switches agents off ("Off" cards; the chip adds "grounding check off") (P83).

14. **Conversation API cost (P86).** A small muted `API cost $0.0184` button at the top-left of the
    conversation, under the top bar, read from the newest answer's `conversation_cost`: four
    decimals under $1, two from $1, `—` with no figure, a `+` when any call went unpriced. Hover or
    focus shows a `role="tooltip"` with the fixed scope sentence and the cost per model; Escape and
    blur close it. It names models and the provider on purpose — the user asked for the breakdown —
    and is separate from the grounding audit, whose no-model-name rule is unchanged.

### UI — generated architecture metadata
The System Architecture and Technical Details overlays are documentation aids that read nothing from
the backend. Their **facts** (tool names, per-agent scopes, REST endpoints, ports, tool count) live in
`src/components/architecture.generated.ts`, produced by `scripts/gen_artifacts.py` — **never hand-edit
it.** `architecture.ts` holds only the editorial layer (labels, roles, prose). Change the code, then
run `make gen`; the contract suite fails if the generated file is stale.

**UI code layout.** `App.tsx` is layout and wiring over two hooks (module map: **P71**). Every persisted key lives in
`storage.ts`; its **values** are pinned by a test, because changing one orphans what users stored.

## Interfaces
The chat contract in [platform/contracts](../platform/CLAUDE.md) is the single seam between the two.
The UI's contract types are **generated** (T6.4, P71): `make gen` writes
`analyst-ui/contract/chat.schema.json` from the contract models and then runs `npm run gen:types`,
which compiles it to `src/contract.generated.ts`. `types.ts` re-exports those and adds only UI-only
types. Never hand-edit either file; `src/contract.test.ts` fails when the TS drifts from the schema,
and `make gen-check` when the schema drifts from the contract. The API owns its OpenAPI. CORS is
enabled for the local UI origin.

## Verification
API: `curl` S1, S2, a cross-domain question, and a failure scenario against the running stack;
validate every payload against the contract; confirm correlation IDs in logs and zero leaks. API tests
run with the orchestrator doubled for validation/error mapping, then with the real orchestrator and a
doubled LLM.

UI: `npm run dev` against the stack, vitest component tests (message rendering, provenance block,
badges, limitation states, Agent Canvas, sidebar, sign-in gate), then the Playwright suite covering the
[acceptance checklist](../tests/CLAUDE.md) items 6–16 — polished initial page, grounded S1 answer with provenance in-conversation, breach
severity clearly presented, cross-domain answer traceable by source, honest limitation, New chat
resets, axe clean, keyboard-only operable, **zero console errors**, no secrets or raw payloads
anywhere. Plus three dedicated flows: the **sign-in gate** (blocks the chat, rejects bad
credentials with a `role="alert"`, keyboard-only sign-in, per-tab session semantics, Sign out, axe
clean in both themes), **conversation delete** (in-row confirm, Cancel and Escape are non-
destructive, deleting the last one leaves exactly one fresh conversation and never zero, and the
browser `DELETE` — which always preflights — returns 200), and **clear all conversations**
(Cancel and Escape are non-destructive, confirming leaves exactly one fresh conversation, the clear
survives a reload, and every `DELETE` returns 200).

The gate must not break the existing specs: `e2e/fixtures.ts` overrides Playwright's built-in `page`
fixture with an `addInitScript` that seeds the session flag, so every pre-gate spec keeps working
unchanged. `e2e/login.spec.ts` deliberately imports the **base** `test` in order to exercise the real
gate.

Layering grep: no service/gateway/datastore/LLM imports or URLs in interface code other than the
public API base URL in the UI.

**Before changing:** contract changes flow [platform/contracts](../platform/CLAUDE.md) → `api/` →
`make gen` (the UI's generated types) → browser tests. Badge-semantics changes sync with the
agents' threshold rules.

**Phase 5+ (recorded, not scheduled):** rate limiting, authn, pooled HTTP clients, cross-session user
history.
