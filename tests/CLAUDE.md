# tests/ — Cross-Component Suites & Acceptance Strategy
> Component of **ChennAI** · map: [root CLAUDE.md](../CLAUDE.md) · records: [decisions](../docs/architecture/decisions.md) · [status](../docs/implementation-status.md)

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

The two "real" tiers live **outside this tree**: the bounded **live-LLM smoke** is `scripts/live_smoke.py`
(`make gate`), the opt-in **per-model capability probe** is `scripts/live_model_check.py`
(`make model-check`, deliberately *not* part of `make gate` — see P51), and the **Playwright browser
acceptance** suite is `interfaces/analyst-ui/e2e/`. UI component tests are vitest files co-located in
`interfaces/analyst-ui/src/` (`make ui-test`), not here.
- **`structure/`** — the **structural guard suite** (P65): pure `ast` + `git` checks that the coding
  standards hold across every tree — no endpoint or env read outside settings, one LLM call site,
  one gateway factory, one-way layering and no cycles, one roster, function size, prompt budget.
  Offenders that predate it sit in `structure/allowlist.toml`, each naming the refactor task that
  removes it; a new offender **and** a stale entry both fail. `make test-structure`, about a second.
- **`evaluation/`** — adversarial tests that break the world on purpose (F1–F5) and verify transparent
  limitation reporting, **plus the routing / tool-selection / grounding evaluation (P52)**: one
  scenario table (`scenarios.py`) shared with the live runner, mechanical graders (`grading.py`),
  the trace recorder (`recording.py`), and the suite's own doubles (`doubles.py`).

## Test taxonomy (binding)
| Tier | LLM | When run |
|---|---|---|
| Unit (in components) | double | every change |
| Contract | none | every schema change |
| **Structure** (`make test-structure`) — coding-standard guards over every tree; allowlist shrinks, never grows without an ADR (P65) | none | every change; the Stop hook runs it |
| Integration | double by default | after affected components change |
| Evaluation (F1–F5) | double | with integration |
| **Eval — fast** (`make eval-fast`) — routing, tool scope, graders + negative controls. No seeds, no stack, **no skips** | double | every change; the Stop hook runs it |
| **Eval — full** (`make eval`) — adds S7–S9 cross-domain on real tool output | double | after agent/gateway/contract changes |
| **Eval — live** (`make eval-live`) — S7–S9, 3 turns; the only tier where a real model routes, picks tools and writes prose | **real** | with the live smoke |
| **Live-LLM smoke** — bounded, via `OPENAI_API_KEY` and the configured model (`config/models.toml`; `OPENAI_MODEL` overrides) | **real** | only after all deterministic tests pass |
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
- **Live-LLM rules (root's LLM configuration & secrets rules):** bounded (≈3–7 calls) — S1 single-domain, one cross-domain, one
  limitation scenario, and one turn exercising a non-default allow-listed model end-to-end (P51).
  Fictional data only. The model comes from `config/models.toml` (or an `OPENAI_MODEL` override), is never silently switched
  mid-run, and the acceptance report **names the model actually used**. If the endpoint is
  unavailable: retry and diagnose reasonably, complete all non-live checks, record a precise external
  blocker — never claim live acceptance passed. Mock LLMs are never sufficient for final acceptance.
  The real API key is used **only** by the live suite via env — never in a fixture or an assertion.
- **Leak assertions** run across API responses, logs, and the browser console.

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
- Refusal probes for every governance boundary (advice, limit approval, market prediction, compliance
  verdict, ticket creation) are **not built** — recorded here as a gap rather than claimed as
  coverage (P52).

**Numeric-claim whitelist check (a documented heuristic).** Implemented in
`evaluation/grading.py::NumericWhitelist` (P52). Every numeric token in a response must match —
after normalizing formatting, units, and rounding — a value in the recorded tool outputs or in the
scenario's manifest entry. Any unmatched numeric claim fails. Non-numeric prose is policed by the
per-claim provenance-integrity checks, not by content matching.

It is a heuristic, and what it deliberately does **not** police is part of the contract: signs
(magnitudes are compared, so signed P&L is graded on magnitude); digits inside data-supplied labels
(`2008 Crisis Replay`, `Rate Shock +300bps`), which are grounded by the string they came from; and
list lengths, which are grounded as counts. Each exemption widens the check, so **every tier that
uses the whitelist also asserts it still rejects invented figures** — a rich corpus otherwise grounds
anything and the check passes for free.

**What each tier grades.** Deterministic: *claims* against the raw payloads recorded through the
guard seam. Live: the *narrative* against the claims — which is the invariant that actually governs
the model, whose synthesis prompt requires every number to appear verbatim in the grounded facts.

**Self-falsification check.** Implemented, not manual (P52). The tool-first guard is an injectable
dependency; `test_grading_unit.py` injects a `NoOpGuard` in-process and asserts the grounding
assertion then **fails** — while separately asserting the gateway really saw the call, so the control
cannot pass by the tool simply never running. The `guard_factory` seam itself is falsified by
removing it: six eval tests fail.

## End-to-end acceptance checklist
The full acceptance run, owned here and pointed to from the root `CLAUDE.md`:

1. Create and load the fictional cross-system seed data.
2. Start all local services via `make dev-up`: six simulators, Atlatica retrieval, MCP gateway, public
   API, chat web app.
3. Verify source-system REST APIs, Atlatica ingestion/retrieval, MCP tool discovery and execution,
   every specialist, and orchestrator synthesis.
4. Run the full contract, integration, end-to-end, and evaluation suites.
4a. Reset the agent configuration (`make agent-config-reset`): saved Agent Canvas edits persist
    across runs and change answers, so the live tiers run on the code defaults (P81). `make gate`
    fails fast when any agent is edited.
5. Run live, bounded end-to-end smoke tests using the configured model, on fictional data only.
6. Open the chat webpage and use browser automation (prefer Playwright) to verify real user-facing
   behaviour.
7. Confirm the initial page is usable, polished, and free of browser-console errors — including the
   demo sign-in gate, which must itself be polished, keyboard-operable, and axe-clean in both themes
   before the chat is reached.
8. Submit a plain-English NSE utilization question; confirm the user message and the grounded
   assistant answer both appear in the conversation.
9. Confirm the answer is readable and displays provenance, source/tool attribution, as-of date, and
   data-quality state.
10. Submit a LimMon breach question; confirm breach severity is clearly presented.
11. Submit a cross-domain question requiring multiple specialists; confirm the combined answer remains
    traceable by source.
12. Submit an ambiguous/stale/unavailable/malformed-data scenario; confirm the chat shows an honest
    limitation, never a fake success.
13. Confirm "New chat" resets conversation state.
14. Confirm no raw API payloads, stack traces, credentials, or secrets appear in the interface or the
    browser console.
15. Verify server logs contain no unhandled errors and no leaked credentials.
16. Stop local test processes cleanly unless the user asked for a running environment.

## Verification
`make test` (deterministic: seed gate → round-trip → contract → agents → orchestrator → API → UI
components → evaluation), `make ui-test` (vitest), then the Playwright suite, then `make gate` for the
live smoke and `make eval-live` for the cross-domain evaluation. A **Stop hook**
(`.claude/settings.json` → `scripts/eval_hook.sh`) runs `make test-structure` when any source tree
changed and `make eval-fast gen-check` when anything under `agents/`, `mcp/` or `platform/contracts/`
changed, and exits 2 on failure so the output goes
back to the model rather than to the user. A **`PostToolUse` hook** (`scripts/format_hook.sh`, P56)
applies ruff's safe fixes to each edited `.py` file and exits 2 with anything it cannot fix;
`make lint` is the whole-tree equivalent. Import roots are declared once, in the repo-root
`pytest.ini` — never with a `sys.path` prelude (`structure/test_imports.py`). Prompt and
code-rendered text is pinned byte-for-byte by `integration/test_prompt_snapshots.py`; only a
deliberate prompt change regenerates it (`CHENNAI_UPDATE_SNAPSHOTS=1`).
The final acceptance report must distinguish: checks that passed; live-model calls actually executed; browser flows actually executed; known external blockers. **Do not report full
completion if any required check has not run or has failed** (root acceptance).

If Playwright cannot run, record a blocker — never fake browser verification.

**Before changing:** expectation changes originate in [docs/scenarios.md](../docs/scenarios.md) and
the seeds, never in a test assertion alone. Keep the live suite bounded; additions need a decisions.md
entry.

**Phase 5+ (recorded, not scheduled):** CI pipeline, coverage floor, load smoke, visual regression,
OpenAPI schema-drift snapshots, chaos-style randomized fault runs, live-LLM adversarial probes,
governance refusal probes, a browser eval tier, and consolidating the ~13 duplicated `ScriptedLLM`
doubles onto `evaluation/doubles.py`.
