"""Live cross-domain evaluation — S7/S8/S9 against the configured model (P52).

The only tier where a real model chooses the specialists, chooses the tools, and writes the prose.
Everything deterministic injects a scripted LLM double, and a double cannot mis-route, cannot pick
the wrong tool and cannot hallucinate — so routing quality, tool-selection quality and fabrication
are only measurable here.

Complements `make gate`, it does not replace it. `scripts/live_smoke.py` keeps its 7 turns
(S1, S15-S18, F2, and the non-default allow-listed model). This adds the three cross-domain turns
nothing covered: `docs/scenarios.md` has defined S7-S9 since Phase 2 and the seed generator emits a
manifest entry for each, but no test ever referenced them.

**Budget: 3 user turns.** Kept out of `make gate` deliberately, following the precedent P51 set
when it kept `make model-check` separate — a different live concern earns its own target rather
than inflating the gate's pinned budget.

Requires: `make dev-up` (simulators, gateway 8300, api 8400) and a valid .env.
Run: `make eval-live`
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "evaluation"))

from chennai_platform.security import redact_text  # noqa: E402
from chennai_platform.shared.config import load_config  # noqa: E402

from grading import (  # noqa: E402
    NumericWhitelist,
    assert_routing,
    assert_source_systems,
    assert_tools_used,
)
from scenarios import SCENARIOS, manifest_entry  # noqa: E402

API = "http://127.0.0.1:8400"
TURN_TIMEOUT = 240.0

_failures: list[str] = []


def _fail(scenario_id: str, msg: str) -> None:
    print(f"  ✗ {scenario_id}: {msg}")
    _failures.append(f"{scenario_id}: {msg}")


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in text.strip().split("\n\n"):
        name, data = None, None
        for line in block.splitlines():
            if line.startswith("event: "):
                name = line[len("event: "):]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: "):])
        if name:
            events.append((name, data or {}))
    return events


def _stream_turn(question: str) -> tuple[list[tuple[str, dict]], dict]:
    """One live turn over SSE. Returns (progress events, the final ChatResponse).

    The stream is the only surface that names which specialists ran — ``ChatResponse`` carries
    ``tools_used`` and ``source_systems`` but never the sub-agents, and the orchestrator
    overwrites ``agent`` on the single-domain path.
    """
    with httpx.stream("POST", f"{API}/api/v1/chat/stream", json={"message": question},
                      timeout=TURN_TIMEOUT) as resp:
        resp.raise_for_status()
        body = "".join(resp.iter_text())
    events = _parse_sse(body)
    final = next((d.get("response", {}) for name, d in events if name == "final"), {})
    return events, final


def _grounded_corpus(scenario_id: str, provenance: list[dict]) -> NumericWhitelist:
    """Evidence the narrative is allowed to state: the grounded claims, plus the manifest.

    The live tier runs over HTTP and cannot reach the in-process guard, so it cannot see the raw
    tool payloads. An earlier version re-read each used tool from the gateway to reconstruct them
    — that was wrong, and the first live run proved it: the model legitimately fetched several
    reporting periods, the re-read guessed one, and perfectly good figures were flagged.

    Grading the narrative against the CLAIMS is both robust and more precisely aimed. The claims
    are assembled in code from real tool output (P14) and the synthesis rule is explicit — the
    orchestrator "restates the specialists' already-grounded figures verbatim", and its own prompt
    says "every number in your answer must appear verbatim in the facts below". So this checks the
    invariant that actually governs the model's prose, rather than an approximation of it.

    Grading the claims themselves against raw payloads still happens — deterministically, in
    ``tests/evaluation/test_cross_domain.py``, where the recorded payloads are genuinely available.
    """
    whitelist = NumericWhitelist()
    whitelist.add(manifest_entry(scenario_id).get("expected", {}))
    for item in provenance:
        whitelist.add(item.get("text", ""))
    return whitelist


def _run_scenario(scenario_id: str) -> None:
    scenario = SCENARIOS[scenario_id]
    print(f"\n--- {scenario_id}: {scenario.description} ---")
    print(f"  Q: {scenario.question}")

    events, final = _stream_turn(scenario.question)
    if not final:
        _fail(scenario_id, "no final event on the SSE stream")
        return

    # No secret ever reaches a payload.
    blob = json.dumps(final)
    if redact_text(blob) != blob:
        _fail(scenario_id, "response payload appears to contain a secret-shaped token")
        return
    if final.get("error_state"):
        _fail(scenario_id, f"answer carried an error_state: {final['error_state']}")
        return

    agents_run = [d.get("agent") for name, d in events
                  if name == "progress" and d.get("stage") == "agent_started" and d.get("agent")]
    statuses = {d.get("agent"): d.get("status") for name, d in events
                if name == "progress" and d.get("stage") == "agent_finished"}
    tools_used = final.get("tools_used", [])
    source_systems = final.get("source_systems", [])

    print(f"  routed to:      {agents_run}  statuses={statuses}")
    print(f"  tools_used:     {tools_used}")
    print(f"  source_systems: {source_systems}")

    # 1. The real model routed to the right specialists.
    try:
        assert_routing(agents_run, scenario.expected_agents)
        print("  ✓ routing")
    except AssertionError as exc:
        _fail(scenario_id, f"routing — {exc}")

    # 2. The real model chose the right tools.
    try:
        assert_tools_used(tools_used, scenario.expected_tools)
        print("  ✓ tool selection")
    except AssertionError as exc:
        _fail(scenario_id, f"tool selection — {exc}")

    # 3. The data came from the right systems, and every claim is individually traceable (S7-S9).
    try:
        assert_source_systems(source_systems, scenario.expected_source_systems)
        print("  ✓ source systems")
    except AssertionError as exc:
        _fail(scenario_id, f"source systems — {exc}")

    provenance = final.get("provenance", [])
    if not provenance:
        _fail(scenario_id, "no provenance on the answer (not grounded)")
    else:
        untraceable = [p for p in provenance
                       if not (p.get("source_system") and p.get("tool") and p.get("as_of_date"))]
        if untraceable:
            _fail(scenario_id, f"{len(untraceable)} claim(s) missing source/tool/as-of provenance")
        else:
            print(f"  ✓ per-claim provenance ({len(provenance)} claims)")

    # 4. Nothing fabricated: every figure in the prose the user reads traces to a grounded claim.
    whitelist = _grounded_corpus(scenario_id, provenance)
    if whitelist.size == 0:
        _fail(scenario_id, "empty whitelist — the grounding check would pass vacuously")
        return

    unmatched = whitelist.unmatched(final.get("message_markdown", ""))
    if unmatched:
        _fail(scenario_id, f"narrative states figure(s) no claim grounded: {unmatched}")
    else:
        print("  ✓ no fabricated figure in the narrative")

    # Vacuity control: a rich corpus can ground almost anything. If figures nobody returned are
    # accepted here, the check above passed for free and proves nothing.
    invented = "It totals $947.31B against $8,123.77M, i.e. 61.83%."
    still_unmatched = whitelist.unmatched(invented)
    if not {"$947.31B", "$8,123.77M", "61.83%"} <= set(still_unmatched):
        _fail(scenario_id, f"whitelist is vacuous — it grounded invented figures "
                           f"(unmatched={still_unmatched})")
    else:
        print("  ✓ whitelist still rejects invented figures (not vacuous)")


def main() -> None:
    cfg = load_config()  # values never printed
    print(f"Live cross-domain evaluation (S7-S9) — configured model: {cfg.openai_model}")
    print("Budget: 3 turns. Separate from `make gate` (P51 precedent).")

    try:
        health = httpx.get(f"{API}/health", timeout=3).json()
    except httpx.HTTPError as exc:
        print(f"  ✗ API not reachable on 8400 ({type(exc).__name__}); run `make dev-up` first.")
        sys.exit(1)
    assert health.get("service") == "chennai-api"

    for scenario_id in sorted(SCENARIOS):
        _run_scenario(scenario_id)

    print()
    if _failures:
        print(f"✗ LIVE EVAL FAILED — {len(_failures)} check(s):")
        for failure in _failures:
            print(f"    - {failure}")
        print(f"  Model actually used: {cfg.openai_model}")
        sys.exit(1)

    print(f"✓ LIVE EVAL PASSED (3 turns) — S7/S8/S9 cross-domain: the model routed to the "
          f"expected specialists, called the expected tools, reached the expected source systems, "
          f"carried per-claim provenance, and stated no ungrounded figure.")
    print(f"  Model actually used: {cfg.openai_model}")


if __name__ == "__main__":
    main()
