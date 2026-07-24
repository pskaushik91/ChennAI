# interfaces/analyst-ui/ — ChennAI Chat Web Application (Final Product)

## Purpose & boundary
The polished, browser-based, ChatGPT-style chat application — **the primary end-user product of the POC**. A user opens one local webpage, asks a plain-English credit-risk question, and receives a grounded ChennAI response in the same conversation. React + TypeScript (decision: lighter approaches allowed only if they demonstrably meet the same quality bar — record in decisions.md if taken). Talks **only** to the [public ChennAI API](../api/CLAUDE.md).

## Links
- Parent: [interfaces/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Contract: [platform/contracts](../../platform/contracts/CLAUDE.md) chat API contract (TypeScript types mirror it) · Demo script: [docs/scenarios](../../docs/scenarios/CLAUDE.md) · Fictional-data notice: [docs/governance](../../docs/governance/CLAUDE.md)

## Governing source documents
- [Platform documentation](<../../../ChennAI_Credit_Risk_Platform_Documentation.md>) — chat UX intent (`madrisk-agent-ui`, decision D7)

## Product requirements (binding)

**Phasing (root §4):** Phase 1 delivers a minimal functional chat page (send a question, see the grounded answer with provenance); the polish bar below is the Phase-2 acceptance target.
0. **Look & feel (binding — root rule 12).** Sharp, modern, clean, professional. Brand palette: `#ecad0a` amber, `#209dd7` blue, `#753991` purple, plus grays. AVOID generic "AI-generated" tells: **no** background gradients, **no** purple backgrounds, **no** gradient buttons, **no** panels/cards with a single accent border down one side. Badge semantics: amber = warning-band utilization, a clear red = hard breach, neutral gray = limitation (F1–F5).
1. Professional, responsive chat layout inspired by modern AI chat products (desktop-first, usable at laptop widths).
2. Conversation area with clearly distinct user and assistant messages.
3. Prominent plain-English text input, submit control, **Enter-to-submit**, loading state, and clear error state.
4. **"New chat"** action that resets the current conversation.
5. Assistant responses rendered as readable business content: headings, lists, tables, warnings, structured risk summaries where returned (markdown rendering of `message_markdown`).
6. **Provenance section on every factual response** — compact but visible: source systems, tools used, as-of date, data-quality state, correlation/request ID. Collapsible is fine; fully hidden is not.
7. Clear visual distinction for **warnings, breaches, unavailable data, ambiguous entities, and tool failures** (e.g. amber warning badge for warning-band utilization, red breach badge for hard breaches, neutral "limitation" styling for F1–F5).
8. Graceful "cannot answer with grounded data" presentation — must never look like a successful factual answer.
9. **Never render**: raw database records, raw MCP payloads, stack traces, API keys, or internal secrets.
10. Streaming responses if the API supports it; otherwise an honest in-progress status (using progress events or a working indicator) followed by the completed answer in the conversation.
11. Footer/notice: fictional demo data disclaimer (link text from docs/governance).

## What must be built later (ordered)
1. Project scaffold (Vite + React + TS; dev server port **5173**; API base URL via env config). Expected future internal layout: standard Vite `src/` with components/, api/, types/ — created at implementation time, not now.
2. TS types mirroring the chat contract; thin API client (fetch/SSE).
3. Chat screen: message list, input bar, loading/error states, New chat.
4. Response rendering: markdown, provenance block, status badges (warning/breach/limitation).
5. Component tests, then browser (Playwright) tests.

## Non-goals
No authentication, multi-user collaboration, production-grade chat-history storage (in-memory conversation only), file upload, voice input, or admin features. No direct access to source systems, the graph store, MCP, or LLM providers. No business logic — presentation of API payloads only.

## Interfaces
Consumes: `POST /api/v1/chat` (+ streaming variant when available). Owns: the web page and its component structure.

## Data / grounding / security / observability
Client-side state only (conversation in memory; reset by New chat). Displays provenance faithfully from the payload — never synthesizes or omits it. Console must stay free of errors and of any payload dumps containing internal details.

## Acceptance criteria
- Browser acceptance flow (root §8 items 6–14) passes end-to-end: polished initial page, S1 question grounded answer with provenance, S2 breach severity clearly presented, cross-domain answer traceable by source, failure scenario shows honest limitation, New chat resets, no console errors, no secrets/raw payloads anywhere.
- Provenance block present on every factual answer; badges match the response's warning/breach/limitation semantics.

## Future test expectations
Component tests (message rendering, provenance block, badge logic, error/limitation states — mocked API); Playwright end-to-end tests proving a typed plain-English question reaches the orchestrator and returns a grounded answer in the same conversation ([tests/integration](../../tests/integration/CLAUDE.md) owns the suite wiring).

## Phase 3 — streaming render, history, sidebar, per-agent model pane (decisions P28, P29)
- **Build:** (a) **streaming render** — consume the API SSE stream, showing progress (`classifying → resolving → agent_running → synthesizing`) then the final answer; (b) **conversation-history persistence** + a **multi-conversation sidebar** scoped to the session (switch / rename / new); (c) a **model pane** listing the **orchestrator + 6 sub-agents** with the model each runs on, letting the user pick **`gpt-5.4-nano` or `gpt-5.4-mini`** per agent — the selection is sent per request as `agent_models` (per session; resets on New chat).
- **Tests:** component tests for the model pane (renders all 7 agents + current models; selecting `mini` updates the request) and the sidebar (switch/new isolates conversations); Playwright: set an agent to `mini`, ask a question, assert the request carried the override and the API honored it (via response metadata / debug echo); streaming renders progressively; all Phase-2 flows still pass; zero console errors; no secrets/raw payloads.
- **Acceptance:** brand look & feel preserved (root rule 12); model pane + per-agent selection work per session; disallowed models rejected upstream; sidebar + history function; streaming renders live.

## Assumptions & Phase 5+
Assumptions: English only; light styling system (recorded in decisions.md). Phase 4 (WS4, P34): accessibility audit + fixes — axe zero serious/critical, full keyboard operability, aria-live streaming, focus management, brand look preserved. Phase 5+: cross-session/user history.

## Before changing this component
Contract changes come from [platform/contracts](../../platform/contracts/CLAUDE.md) via [api/](../api/CLAUDE.md); update TS types and browser tests together; visual changes to badge semantics sync with agent threshold rules ([agents/nse-stress](../../agents/nse-stress/CLAUDE.md), [agents/limmon](../../agents/limmon/CLAUDE.md)).

## Execution & verification
`npm run dev` against the running stack; execute the Playwright suite; manually spot-check the demo script from [docs/scenarios](../../docs/scenarios/CLAUDE.md). Complete when the full browser acceptance flow passes with zero console errors and clean visuals.
