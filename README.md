# ChennAI

Agentic counterparty credit-risk platform for **Bank of Madras** — a locally runnable proof of
concept. Ask a plain-English credit-risk question in a chat UI and get a grounded answer with full
provenance: source system, tool, as-of date, and data-quality state on every claim.

> **Everything here is fictional.** "Bank of Madras", all counterparties, and all data are invented
> demo material. Nothing in this repo is real bank data, financial advice, or a credit decision.

## Quickstart

Requires Python 3.14+, Node 20+, and an `OPENAI_API_KEY` in `ChennAI/.env` (git-ignored).

```bash
make setup     # venv + install the platform package + npm install
make seeds     # generate the fictional dataset and load all six databases
make dev-up    # start the full stack
```

Then open **http://localhost:5173** and sign in with the demo credentials **`test` / `test`**.

That sign-in is a **cosmetic demo gate**, not authentication: it runs entirely in the browser, sends
nothing to the API, guards no endpoint, and protects nothing. It exists so ChennAI has a realistic
landing page. The API is unauthenticated by design (root rule 10, decision P48). It is scoped to the
browser tab, so a new tab shows it again.

`make seeds` is required before the first `make dev-up` — the databases and seed JSON are
**generated, not committed** (deterministic, fixed `RANDOM_SEED`, so everyone gets identical data).
`make dev-up` fails with a clear message if you skip it. Stop everything with `make dev-down`.

## Ports

| Service | Port |
|---|---|
| Chat UI (Vite dev server) | 5173 |
| Public query API | 8400 |
| Shared MCP gateway | 8300 |
| Atlatica retrieval | 8200 |
| Source-system simulators | 8101–8106 |

## Testing

```bash
make test         # deterministic: contract, integration, evaluation (no live LLM)
make ui-test      # vitest component tests
make gen-check    # fail if generated artifacts are stale
make gate         # bounded live-LLM smoke against the running stack
make model-check  # live per-model capability probe for every allow-listed model
```

Browser acceptance runs from `interfaces/analyst-ui` via `npx playwright test` with the stack up.

## Where to read next

[`CLAUDE.md`](CLAUDE.md) is the canonical index — architecture, the hard rules, and a map of every
component, plus the rules every doc in this repo follows (§9). Each component directory has its own
`CLAUDE.md`. Decisions are recorded in
[`docs/architecture/decisions.md`](docs/architecture/decisions.md) and current state in
[`docs/implementation-status.md`](docs/implementation-status.md) — both open with an index, so look
things up there rather than reading either front to back.
