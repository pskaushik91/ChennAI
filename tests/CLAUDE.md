# tests/ — Cross-Component Suites & Acceptance Strategy

## What it is
The project-wide suites that cross component boundaries. Component-local unit tests live with their
components; this tree tests the seams and the whole.

- **`contract/`** — deterministic schema conformance for every public interface: all six simulators'
  REST endpoints, the Atlatica retrieval API, the public chat API, and **every MCP tool on both
  transports** (discovery + execution + HTTP↔stdio parity). Also asserts the generated architecture
  artifacts are not stale. No LLM; runs in seconds.
- **`integration/`** — behaviour across real boundaries: the seed-consistency gate, the Atlatica
  ingestion round-trip, each specialist against seeded systems, orchestrator multi-agent flows, API
  flows, the chat-memory store, and per-agent model selection.

The two "real" tiers live **outside this tree** (this file previously said they were in
`integration/`, which was wrong): the bounded **live-LLM smoke** is `scripts/live_smoke.py`
(`make gate`), the opt-in **per-model capability probe** is `scripts/live_model_check.py`
(`make model-check`, deliberately *not* part of `make gate` — see P51), and the **Playwright browser
acceptance** suite is `interfaces/analyst-ui/e2e/`. UI component tests are vitest files co-located in
`interfaces/analyst-ui/src/` (`make ui-test`), not here.
- **`evaluation/`** — adversarial tests that break the world on purpose (F1–F5) and verify transparent
  limitation reporting.

## Test taxonomy (binding)
| Tier | LLM | When run |
|---|---|---|
| Unit (in components) | double | every change |
| Contract | none | every schema change |
| Integration | double by default | after affected components change |
| Evaluation (F1–F5) | double | with integration |
| **Live-LLM smoke** — bounded, via the configured `OPENAI_API_KEY` + `OPENAI_MODEL` | **real** | only after all deterministic tests pass |
| **Browser acceptance** — Playwright against the real chat page | real (final run) | final acceptance |

## Binding rules
- **Assert against the seed expectations manifest**, never against figures hard-coded in a spec or a
  test. Characteristics and invariants come from [docs/scenarios.md](../docs/scenarios.md); the
  concrete values come from [data/seeds](../data/CLAUDE.md).
- **Public interfaces only.** Never validate a source system by reading its SQLite. The single
  exception is graph-store counts *inside* the ingestion round-trip check.
- **Never weaken a limitation-behaviour assertion to make an implementation pass** — that inverts the
  evaluation suite's purpose. Changes require a `docs/architecture/decisions.md` entry.
- **A plausible-looking fabricated success is a test failure**, even when the prose reads well.
- **Contract coverage is total:** every public endpoint and every registered MCP tool has at least one
  passing contract test, checked against each service's OpenAPI and the gateway registry. Adding a
  tool without an F1-style failure test for it fails the coverage check.
- **Live-LLM rules (root §6):** bounded (≈3–7 calls) — S1 single-domain, one cross-domain, one
  limitation scenario, and one turn exercising a non-default allow-listed model end-to-end (P51).
  Fictional data only. The model comes from env, is never silently switched
  mid-run, and the acceptance report **names the model actually used**. If the endpoint is
  unavailable: retry and diagnose reasonably, complete all non-live checks, record a precise external
  blocker — never claim live acceptance passed. Mock LLMs are never sufficient for final acceptance.
  The real API key is used **only** by the live suite via env — never in a fixture or an assertion.
- **Leak assertions** (`assert_no_secrets`) run across API responses, logs, and the browser console.

## The failure modes (evaluation)
- **F1 unavailable tool/service** → agent result `FAILED`/`PARTIAL` naming the tool and system; the
  chat shows the limitation; zero invented figures.
- **F2 ambiguous entity** → the orchestrator returns a clarification listing candidates, never
  auto-picks; the UI renders it as a question, not an answer.
- **F3 stale data** → `data_quality=STALE` prominent in provenance and message; staleness is never
  presented as current.
- **F4 malformed upstream** → gateway returns `MALFORMED_UPSTREAM`; the agent reports it; no partial
  parsing into a confident answer.
- **F5 cross-system conflict** → synthesis presents both values with sources and flags the conflict;
  never averages, never silently picks.
- Plus refusal probes for every governance boundary (advice, limit approval, market prediction,
  compliance verdict, ticket creation).

**Numeric-claim whitelist check (a documented heuristic).** Every numeric token in a final response
must match — after normalizing formatting, units, and rounding — a value in the tool outputs recorded
under that correlation ID or in the scenario's manifest entry. Any unmatched numeric claim fails.
Non-numeric prose is policed by the per-claim provenance-integrity checks, not by content matching.

**Self-falsification check.** The runtime's tool-first guard is an injectable dependency; the
self-check injects a no-op guard in-process and asserts the grounding tests then **fail** — proving
the suite detects what it claims to.

## Verification
`make test` (deterministic: seed gate → round-trip → contract → agents → orchestrator → API → UI
components → evaluation), `make ui-test` (vitest), then the Playwright suite, then `make gate` for the
live smoke. The final acceptance report must distinguish: checks that passed; live-model calls
actually executed; browser flows actually executed; known external blockers. **Do not report full
completion if any required check has not run or has failed** (root §8).

If Playwright cannot run, record a blocker — never fake browser verification.

**Before changing:** expectation changes originate in [docs/scenarios.md](../docs/scenarios.md) and
the seeds, never in a test assertion alone. Keep the live suite bounded; additions need a decisions.md
entry.

**Phase 5+ (recorded, not scheduled):** CI pipeline, coverage floor, load smoke, visual regression,
OpenAPI schema-drift snapshots, chaos-style randomized fault runs, live-LLM adversarial probes.
