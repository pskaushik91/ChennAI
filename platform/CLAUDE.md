# platform/ — Cross-Cutting Python Foundations
> Component of **ChennAI** · map: [root CLAUDE.md](../CLAUDE.md) · records: [decisions](../docs/architecture/decisions.md) · [status](../docs/implementation-status.md)

## What it is
The one installable package (`chennai_platform`) every backend component imports — the only code any
two components may both depend on. Four subpackages:

- **`contracts/`** — the machine-authoritative definition of every shape that crosses a component
  boundary. **The highest-blast-radius component in the repo.**
- **`shared/`** — config loading, the single OpenAI-compatible LLM client, correlation IDs, money/date
  formatting, the reporting `calendar`, typed errors (with **`error_body()`**, the only place the
  error envelope dict is built), **`service.install_common()`** — the one FastAPI scaffold for all
  nine apps (correlation, optional fault hook, `ChennAIError` + `RequestValidationError` handlers,
  `/health` + `/ready`; T2.1), **`http`** — the one place httpx clients are built (per call, P45) and
  responses read (`safe_json`, `parse_error`, `correlation_headers`; T2.2), and **`settings`** — the one reader of non-LLM
  runtime settings (endpoints, timeouts, local paths) from `config/services.toml` + env overrides,
  read on every `load_settings()` call and never cached at import (P66). `settings_cli` prints the
  process table for the shell scripts.
- **`observability/`** — `get_logger()`, whose formatter redacts every record. Correlation-ID
  middleware is `shared/service.py::install_common`, for every app; tool-call audit records are
  written by the gateway's `invoke.py`.
- **`security/`** — secret redaction: `redact_text()`, `redact_config()`, `SECRET_ENV_KEYS`. Env
  validation is `load_config()`, which fails naming the missing variable.

No FastAPI apps, routes, agents, MCP servers, business logic, or DB access live here, and platform
code never re-exports component code.

## Binding rules

### Contracts are the single source of truth
If a shape crosses a component boundary it is defined **here and only here** — nowhere else.
Duplicating a schema in a service, agent, or the UI is a defect.

- **Envelope**, on every data-bearing response: `source_system`, `as_of_date` (ISO date),
  `data_quality` (`COMPLETE|PARTIAL|STALE`), `correlation_id`. Money is **numeric USD** — never a
  formatted string like `"2.09B"`. Phase-4 FX fields are additive; USD stays the reporting and
  threshold currency.
- **Error shape**, on all REST + MCP:
  `{"error": {"code", "message", "correlation_id", "details"}}` with deterministic codes
  (`NOT_FOUND`, `VALIDATION_ERROR`, `UPSTREAM_UNAVAILABLE`, `MALFORMED_UPSTREAM`, `STALE_DATA`,
  `AMBIGUOUS_ENTITY`, `INTERNAL_ERROR`).
- **REST conventions:** base path `/api/v1`, `GET /health` (liveness) + `GET /ready` (readiness incl.
  DB check) outside it, `limit`/`offset` + `total` pagination, filtering by canonical IDs and dates.
- **Agent-result schema:** `{agent, status: OK|PARTIAL|FAILED|REFUSED, claims: [{text, value?,
  source_system, tool, as_of_date, data_quality}], warnings, limitations, correlation_id}` —
  per-claim provenance is mandatory. A free-text-only result is invalid. Additive (P58):
  `tool_calls` (the code-recorded ledger — agent, tool, arguments, outcome), `agents_consulted`,
  and an advisory `evaluation` verdict; all default-empty, so pre-P58 results still validate.
- **Validation is a grounding mechanism.** A response that fails validation is malformed upstream
  data, surfaced as a limitation — never silently coerced.
- **Additive changes preferred:** new fields optional, so existing consumers keep validating.

### Secrets
`ChennAI/.env` is opaque (root's LLM configuration & secrets rules). Values from env are never logged, printed, serialized, or
included in an exception — error messages name the missing *variable*, never its value. Redaction is
applied to every log record, not assumed. `redact_text()` must catch the configured key even when
embedded in a larger string. `.env` and `*.db` stay git-ignored; never force-add.

### LLM access
`get_llm_client()` / `get_async_llm_client()` (its `AsyncOpenAI` twin, used on the async agent/API
path — P45) — plus `get_evaluator_client()` (P58) — are the **only** LLM entry points in the entire
platform. All build from config alone: no
hard-coded provider endpoint, no hard-coded provider key, and no hard-coded model name anywhere in
source. **Model names and selection policy live in `config/models.toml`** (committed, reviewable —
P61); keys and provider endpoints live in `.env`. Every file value is overridable by its environment
variable (`OPENAI_MODEL`, `EVALUATOR_MODEL`, `EVALUATOR_REASONING_EFFORT`), so env still wins. Both set a bounded per-request
timeout (`Config.timeout_seconds` — `LLM_TIMEOUT_SECONDS`, default 60 in `config/services.toml`) — the SDK default of 600 s lets one stalled provider call
outlast a whole specialist budget (observed live, P45). `allowed_models()` reads `[selectable].models` from that file on every call (P66) — an empty list is a startup error, never a silent default (BUG-9) — the fixed set the UI may
select per agent, enforced by the API at its boundary (P29, P50, P61) and served to the Agent Canvas
by `GET /api/v1/agents` (P81), so the UI cannot drift from the file. `get_evaluator_client()` builds the grounding evaluator's client from the optional
`EVALUATOR_API_KEY` / `EVALUATOR_MODEL` / `EVALUATOR_BASE_URL` triple — a **second provider**, not a
second model string — and returns `None` when unset, which simply leaves `evaluation` null on every
response. Its model is deliberately **not** in `allowed_models()` (that set is probed against the
default client by `make model-check`) and all three names are in `SECRET_ENV_KEYS`, so no evaluator
model or endpoint ever reaches a payload or a log (P58). Deterministic test doubles are injectable for non-live tests.

**`chat_complete(client, *, model, messages, options=CallOptions(...))` is the one chat-completions
call site** (T4.2, P69): it sends `tools`/`tool_choice="auto"`, `response_format` and `extra_body`
only when set, applies `model_call_kwargs`, and returns `choices[0].message`; `parse_json_reply`
validates a JSON-mode reply into a Pydantic model (`None` on failure), and `assistant_message_dict`
turns a reply back into a messages entry. `tests/structure` allows `.chat.completions.create` here
and in `scripts/live_model_check.py` only.

**Cost metering (P86).** `chat_complete` also reports each call to `shared/usage.py`'s `CostMeter`,
held in a ContextVar that `metering()` opens around a unit of work (the API: one chat turn), so
parallel specialist tasks share it with no parameter threaded through the agents. Cost is the
provider's own `usage.cost` — never a price table; a call with no reported cost, or cancelled or
timed out in flight, counts as `unreported`. No meter open means a no-op.

`model_call_kwargs(model)` lives here too, beside the factories: provider **capability quirks** for
allow-listed models, applied by `chat_complete` to every request. It returns a
fresh dict, and `{}` for any model not in its table — so unlisted models behave exactly as before.
Its table is `[selectable.call_kwargs]` in `config/models.toml` (P61); it exists because P50's
`gpt-5.6-luna` rejected function tools unless `reasoning_effort="none"` was sent. It is empty today:
both selectable models run tools bare, and Muse Ember refuses `"none"` (P85). These are facts about
an endpoint, not preferences — `make model-check` verifies them. `OPENAI_MODEL` remains in
`SECRET_ENV_KEYS`, so keep the table out of `redact_config()` payloads and logs. Model names reach
the UI only on purpose: the **evaluator's**, which the audit popup names (P59), and each agent's
answering model in the Agent Canvas payload, `GET /api/v1/agents` (P80), and the per-model cost
breakdown on each chat response (P86).

## Interfaces
Owns the Pydantic v2 models (which double as the JSON-Schema source), `load_config()`,
`get_llm_client()` / `get_async_llm_client()`, `new_correlation_id()`, formatting helpers,
`get_logger()`, `install_common()` (correlation middleware), `redact_text()`,
`redact_config()`. Consumed by import only — by every service, the gateway, all agents,
retrieval, the public API, seeds, and the test suites.

Correlation-ID header: `X-Correlation-ID`, accepted or generated, returned on every response.

## Verification
Unit tests (config with fake env, redaction, envelope validation, leak tests asserting
no secret substrings in logs or exception text), then the full [contract suite](../tests/CLAUDE.md) —
which is effectively this component's acceptance test. One correlation ID must trace a chat question
end-to-end (UI → API → orchestrator → agent → MCP tool → service), and every MCP tool call must
produce exactly one audit record.

**Before changing:** any schema change is a breaking-change candidate for every consumer. Identify
them all (services, gateway, agents, retrieval, API, UI types, tests), update them together — a
chat-contract change regenerates the UI's types with `make gen` (P71) — rerun the full contract suite, and log it in `docs/architecture/decisions.md`.

**Phase 5+ (recorded, not scheduled):** versioned per-contract packaging, retry/budget middleware,
OpenTelemetry, per-domain audit stores when the MCP servers split.
