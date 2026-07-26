# interfaces/ — Public API & Chat Web Application

## What it is
The two user-facing surfaces:

- **`api/`** — the public ChennAI query API (FastAPI, port **8400**). A thin transport/validation
  layer: it accepts a chat turn, invokes the [orchestrator](../agents/CLAUDE.md), and returns the
  structured grounded response. No agent logic, no direct tool/LLM/service access.
- **`analyst-ui/`** — the polished, browser-based, ChatGPT-style chat application (React +
  TypeScript, Vite dev server port **5173**). **The primary end-user product of the POC.** No business
  logic — it presents API payloads.

Strict layering (root rule 2): the UI calls **only** the public API; the API invokes **only** the
orchestrator. Neither touches services, datastores, MCP tools, or LLM providers.

## Binding rules

### API
- `POST /api/v1/chat` — request `{message, conversation_id?, history?, agent_models?}`; response per
  the chat contract: `message_markdown`, structured `provenance[]` (per claim: `source_system`,
  `tool`, `as_of_date`, `data_quality`), `source_systems`, `tools_used`, `as_of_date`,
  `data_quality`, `correlation_id`, `warnings[]`, `limitations[]`, `error_state?`.
- `POST /api/v1/chat/stream` — SSE, emitting the ordered progress events then the final payload.
  Non-streaming `/chat` remains the **honest fallback**, never a fake progress animation. The SSE
  endpoint uses `asyncio.Queue` + `create_task` and **cancels the orchestrator on client disconnect**
  (P45).
- **Refuse to return a response missing mandatory provenance fields** — contract validation on the way
  out is this component's grounding duty. Pass orchestrator results through faithfully; never
  synthesize or invent provenance.
- **Never leak.** An orchestrator failure maps to a structured `error_state`/`INTERNAL_ERROR` with the
  correlation ID — **never a stack trace or raw payload** in the response. A malformed request is
  `VALIDATION_ERROR`. A disallowed model in `agent_models` is `VALIDATION_ERROR`: the API enforces the
  `{gpt-5.4-nano, gpt-5.4-mini}` allowlist at its boundary (P29), keeping the contract
  transport-neutral.
- A `PARTIAL` result keeps its grounded narrative and reports `data_quality=PARTIAL` with the failed
  domains in `limitations`.
- **Conversation memory** is orchestrated here, not in agents (P16): each turn writes the turn +
  deterministically linked entities + light LLM-extracted facts to [memory/](../memory/CLAUDE.md)
  keyed by `conversation_id`, then passes the compact context into the agent call. Agents stay pure.
  A memory failure must never block or unground an answer.
- No auth, no user sessions, no UI serving.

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
   data-quality state, correlation ID. Collapsible is fine; **fully hidden is not.**
5. **Badge semantics:** amber = warning-band utilization, a clear red = hard breach, neutral gray =
   limitation (F1–F5). These must stay in sync with the agents' code-computed severity.
6. A "cannot answer with grounded data" state must **never look like a successful factual answer**.
7. **Never render** raw database records, raw MCP payloads, stack traces, API keys, or internal
   secrets — in the DOM or the console.
8. Streaming render of the SSE progress events, then the answer; multi-conversation sidebar with
   session-scoped history; a model pane listing the orchestrator + 6 specialists letting the user pick
   `gpt-5.4-nano` or `gpt-5.4-mini` per agent, sent per request as `agent_models` (P29).
9. **Accessibility (P34/WS4):** zero serious/critical axe violations, full keyboard operability,
   `aria-live` streaming updates, managed focus — while preserving the brand look.
10. Footer notice: the fictional demo-data disclaimer.
11. Client-side state only; the conversation is in memory plus session-scoped local persistence.

### UI — generated architecture metadata
The System Architecture and Technical Details overlays are documentation aids that read nothing from
the backend. Their **facts** (tool names, per-agent scopes, REST endpoints, ports, tool count) live in
`src/components/architecture.generated.ts`, produced by `scripts/gen_artifacts.py` — **never hand-edit
it.** `architecture.ts` holds only the editorial layer (labels, roles, prose). Change the code, then
run `make gen`; the contract suite fails if the generated file is stale.

## Interfaces
The chat contract in [platform/contracts](../platform/CLAUDE.md) is the single seam between the two —
the UI's TypeScript types mirror it. The API owns its OpenAPI. CORS is enabled for the local UI origin.

## Verification
API: `curl` S1, S2, a cross-domain question, and a failure scenario against the running stack;
validate every payload against the contract; confirm correlation IDs in logs and zero leaks. API tests
run with the orchestrator doubled for validation/error mapping, then with the real orchestrator and a
doubled LLM.

UI: `npm run dev` against the stack, vitest component tests (message rendering, provenance block,
badges, limitation states, model pane, sidebar), then the Playwright suite covering root §8 items
6–14 — polished initial page, grounded S1 answer with provenance in-conversation, breach severity
clearly presented, cross-domain answer traceable by source, honest limitation, New chat resets, axe
clean, keyboard-only operable, **zero console errors**, no secrets or raw payloads anywhere.

Layering grep: no service/gateway/datastore/LLM imports or URLs in interface code other than the
public API base URL in the UI.

**Before changing:** contract changes flow [platform/contracts](../platform/CLAUDE.md) → `api/` →
`analyst-ui/` types → browser tests. Badge-semantics changes sync with the agents' threshold rules.

**Phase 5+ (recorded, not scheduled):** rate limiting, authn, pooled HTTP clients, cross-session user
history.
