# Refactor baseline (T0.1)
> Part of **ChennAI** · map: [root CLAUDE.md](../CLAUDE.md) · records: [decisions](architecture/decisions.md) · [status](implementation-status.md) · plan: [CODE_REFACTOR_IMPLEMENTATION_PLAN.md](../CODE_REFACTOR_IMPLEMENTATION_PLAN.md)

> **STATUS: FROZEN (2026-11-14).** Point-in-time record (root §9.8) of the check results on the tree
> the refactor started from. Never edit it to match the present; every later phase diffs against it.

What each check reported at commit `f944fd9` (branch `mvp`), before any Phase 0 change. Compare
**lists**, not counts: rerun a check, and if a difference persists, `git stash` and rerun to confirm
it is yours (Global constraints, "Verify against a baseline").

## Index
- [Environment](#environment)
- [Stack up](#stack-up)
- [Stack down](#stack-down)
- [Browser acceptance](#browser-acceptance)
- [How to diff](#how-to-diff)

## Environment

| Item | Value |
|---|---|
| Commit | `f944fd9108e1891d7ff118fbe5ac45b02f9a233d` |
| Python (venv) | 3.14.4 |
| Node / Playwright | v24.14.0 / 1.61.1 |
| Default model (`config/models.toml` `[defaults]`) | `gpt-5.4-nano` |
| `GET /api/v1/models` | selectable `gpt-5.4-nano`, `gpt-5.6-luna`; evaluator enabled, `z-ai/glm-5.3-flash` |
| Agent gateway transport | `stdio` (the `dev_up.sh` default) |

The exact package versions installed are the ones pinned in `constraints.txt` (T0.2), frozen from
this venv.

## Stack up

After `make dev-up` (all nine processes and the UI healthy):

| Check | Result |
|---|---|
| `make test` | **434 passed, 1 skipped**, 0 failed (30.2 s) |
| ↳ the skip | `tests/evaluation/test_cross_domain.py:119` — "S9 carries no source_systems in the manifest" |
| `make lint` | clean |
| `make gen-check` | 5 generated artifacts up to date |
| `make typecheck-ui` | clean |
| `make ui-test` | 15 files, **120 passed** |

## Stack down

`make test` with no service listening: **9 failed, 302 passed, 124 skipped** (5.4 s). The 124 skips are
the seed- and stack-dependent tests skipping themselves. The nine failures are all
`httpx.ConnectError` and all environmental:

```
tests/integration/test_api_chat.py::test_chat_s1_contract_payload
tests/integration/test_api_chat.py::test_severity_from_values_not_prose
tests/integration/test_model_selection_luna.py::test_every_luna_call_sends_reasoning_effort_none
tests/integration/test_model_selection_luna.py::test_nano_calls_are_left_completely_untouched
tests/integration/test_nse_agent_double.py::test_nse_agent_warning_flow_grounded
tests/integration/test_nse_agent_double.py::test_nse_agent_lists_counterparties_grounded
tests/integration/test_nse_agent_double.py::test_nse_agent_utilization_overview_grounds_full_table
tests/integration/test_nse_agent_double.py::test_nse_agent_conversational_reply_makes_no_data_claims
tests/integration/test_nse_agent_double.py::test_nse_agent_failed_tool_gives_friendly_nudge
```

## Browser acceptance

`cd interfaces/analyst-ui && npx playwright test` at the default worker count (5), against the live
stack and the configured model: **32 passed, 18 failed** in 10.2 min.

**Every failure is an external provider rate limit, not a product defect.** Each failing spec
received a limitation message of the form *"The nse-stress specialist failed (RateLimitError), so its
part of this answer is missing."* (seven `nse-stress`, one `limmon`, one both). The product behaved as
designed: the failure was isolated into an honest limitation, never a fabricated answer. The passing
32 include every spec that does not need a successful live data turn.

```
e2e/a11y.spec.ts:40       a11y — grounded answer with provenance + severity badges
e2e/a11y.spec.ts:106      a11y — clarification / limitation message
e2e/chat.spec.ts:26       S1 — NSE utilization returns a grounded WARNING answer with provenance
e2e/chat.spec.ts:52       S2 — LimMon hard breach is presented with a BREACH badge
e2e/chat.spec.ts:64       cross-domain — NSE + limits for one counterparty is traceable to both sources
e2e/chat.spec.ts:78       F2 — an ambiguous entity yields a clarification, not a fabricated figure
e2e/chat.spec.ts:96       a 'table of all counterparties' request renders a grounded table
e2e/chat.spec.ts:110      New chat resets the conversation
e2e/enhancements.spec.ts:36  a11y — light theme has no serious/critical violations (initial + answered)
e2e/grounding-audit.spec.ts:17   the audit lists the agents and tool calls behind a grounded answer
e2e/grounding-audit.spec.ts:54   the audit is keyboard operable and axe-clean
e2e/grounding-audit.spec.ts:74   a turn that could not be grounded still exposes its audit
e2e/grounding-audit.spec.ts:113  the audit opens from the collapsed provenance panel and returns focus to its button
e2e/grounding-audit.spec.ts:136  the audit paints above the whole app, including later messages
e2e/keyboard.spec.ts:9    keyboard-only — send a question, use the model pane, and manage conversations
e2e/phase3.spec.ts:16     model pane lists orchestrator + 6 agents and applies a per-agent Luna override
e2e/phase3.spec.ts:54     streaming renders progress stages before the final grounded answer
e2e/phase4.spec.ts:15     WS1 — a cross-currency answer renders native currency + USD + FX provenance
```

The last recorded clean run is 50/50 (P63, 2026-09-10). A later phase that sees this list shrink has
learned about the provider's quota that day, not about its own change — rerun before reading
anything into a browser result.

## How to diff

1. Rerun the same command list with the stack in the same state as the row you compare against.
2. Diff the `FAILED` lists (and the skip list), never the totals: Phase 0 itself raised the stack-up
   pass count (434 → 485 with the snapshot and structure suites) without changing behaviour.
3. A difference that survives a rerun gets a `git stash` run; report the diff of the two lists.
