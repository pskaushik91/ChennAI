# ChennAI

Agentic counterparty credit-risk platform for **Bank of Madras** — a locally runnable proof of
concept. Ask a plain-English credit-risk question in a chat UI and get a grounded answer with full
provenance: source system, tool, as-of date, and data-quality state on every claim.

> **Everything here is fictional.** "Bank of Madras", all counterparties, and all data are invented
> demo material. Nothing in this repo is real bank data, financial advice, or a credit decision.

## Quickstart

Requires Python 3.14+ and Node 20+.

Configuration is split by what it is (**P61**). **Secrets and provider endpoints** go in
`ChennAI/.env`, which is git-ignored — `OPENAI_API_KEY` and `OPENAI_BASE_URL` are required:

```
OPENAI_API_KEY=...          # an OpenRouter key: the configured models are OpenRouter ids (P78, P85)
OPENAI_BASE_URL=...         # https://openrouter.ai/api/v1
OPENROUTER_API_KEY=...      # optional: the independent grounding evaluator
EVALUATOR_BASE_URL=...      # its OpenAI-compatible endpoint, e.g. .../api/v1
```

**Model names and selection policy** go in [`config/models.toml`](config/models.toml), which is
committed, so which models you run is reviewable and diffable rather than buried in a secrets file
or hard-coded in source: the default model, the set the UI offers per agent, and the evaluator's
model. Any value there can be overridden by an environment variable (`OPENAI_MODEL`,
`EVALUATOR_MODEL`, `EVALUATOR_REASONING_EFFORT`) so a deployment can pin a model without editing
the repo.

Leave the evaluator's key unset and every answer behaves exactly as before — the audit popup still
shows the full tool-call ledger and the code-computed grounding checks, simply with no independent
model's opinion.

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

Every port, host and start command is defined once, in [`config/services.toml`](config/services.toml)
(P66) — `make dev-up`, the Python services and the UI all read it. To list them:

```bash
./.venv/bin/python -m chennai_platform.shared.settings_cli --processes
```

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
