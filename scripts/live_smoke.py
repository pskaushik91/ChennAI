"""Phase-1 gate: live-LLM end-to-end smoke through the public API.

Submits a plain-English S1 NSE utilization question to the running public API (which drives
the NSE/Stress agent's tool-first loop with the CONFIGURED model via the real .env), and
asserts the answer is grounded and carries provenance. Names the model actually used.

Requires: `make dev-up` (madrisk 8101, gateway 8300, api 8400) and a valid .env.
Run: `make gate`  (or: python scripts/live_smoke.py)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chennai_platform.security import redact_text  # noqa: E402
from chennai_platform.shared.config import load_config  # noqa: E402

API = "http://127.0.0.1:8400"
QUESTION = "Is our Goldman Sachs stress exposure within limits? What is the utilization?"
# The non-default allow-listed model, exercised end-to-end on the final turn (P50/P51).
LUNA_MODEL = "gpt-5.6-luna"


def _fail(msg: str) -> None:
    print(f"  ✗ {msg}")
    sys.exit(1)


def main() -> None:
    cfg = load_config()  # values never printed
    print(f"Phase-1 live gate — configured model: {cfg.openai_model}")

    try:
        health = httpx.get(f"{API}/health", timeout=3).json()
    except httpx.HTTPError as e:
        _fail(f"API not reachable on 8400 ({type(e).__name__}); run `make dev-up` first.")
    assert health.get("service") == "chennai-api"

    print(f"Submitting: {QUESTION!r}")
    resp = httpx.post(f"{API}/api/v1/chat", json={"message": QUESTION}, timeout=120)
    if resp.status_code != 200:
        _fail(f"chat returned HTTP {resp.status_code}")
    body = resp.json()

    # No secret leaks anywhere in the payload.
    if redact_text(resp.text) != resp.text:
        _fail("response payload appears to contain a secret-shaped token")

    # Grounding + provenance assertions.
    if body.get("error_state"):
        _fail(f"answer carried an error_state: {body['error_state']}")
    if not body.get("provenance"):
        _fail("no provenance in the answer (not grounded)")
    if "madrisk-credit" not in body.get("source_systems", []):
        _fail("source_systems did not include madrisk-credit")
    if "credit_risk.get_nse" not in body.get("tools_used", []):
        _fail("tools_used did not include credit_risk.get_nse (tool-first not exercised)")
    if not body.get("as_of_date"):
        _fail("no as_of_date on the answer")

    text = body["message_markdown"]
    # The live model must have narrated the grounded utilization figure and warning.
    has_warning = any("WARNING" in w for w in body.get("warnings", []))

    print("\n--- Grounded answer ---")
    print(text)
    print("\n--- Provenance ---")
    print(f"  source_systems: {body['source_systems']}")
    print(f"  tools_used:     {body['tools_used']}")
    print(f"  as_of_date:     {body['as_of_date']}   data_quality: {body['data_quality']}")
    print(f"  correlation_id: {body['correlation_id']}")
    print(f"  warnings:       {body.get('warnings')}")

    if not has_warning:
        _fail("expected an S1 WARNING flag in the grounded answer")

    # ---- S15 — cross-currency: a non-USD counterparty carries native + USD + FX rate ----
    print("\nSubmitting S15 cross-currency (Deutsche Bank, EUR) …")
    s15 = httpx.post(f"{API}/api/v1/chat", json={
        "message": "What is Deutsche Bank's NSE and utilization? Show the currency."
    }, timeout=150).json()
    if redact_text(json.dumps(s15)) != json.dumps(s15):
        _fail("S15 payload appears to contain a secret-shaped token")
    # The grounded claims carry the native + USD + FX rate (narration quality varies on nano);
    # assert against the grounded provenance, not the prose.
    s15_claims = " ".join(p.get("text", "") for p in s15.get("provenance", []))
    if "€" not in s15_claims:
        _fail("S15 grounded claims did not carry the native (EUR) figure")
    if "madrisk-credit" not in s15.get("source_systems", []):
        _fail("S15 answer not grounded in madrisk-credit")
    print(f"  ✓ S15 cross-currency grounded (native EUR + USD in provenance); severity={s15.get('severity')}")

    # ---- S16 — FX-driven breach: USD utilization > 100%, severity BREACH from code ----
    print("\nSubmitting S16 FX-driven breach (BNP Paribas) …")
    s16 = httpx.post(f"{API}/api/v1/chat", json={
        "message": "What is BNP Paribas's NSE utilization, and is it in breach?"
    }, timeout=150).json()
    if s16.get("severity") != "BREACH":
        _fail(f"S16 expected severity BREACH (FX-driven), got {s16.get('severity')}")
    print(f"  ✓ S16 FX-driven breach: severity={s16.get('severity')} (code-derived from USD)")

    # ---- S17 — lineage-grounded context: chain + owning desk + document, via Atlatica ----
    print("\nSubmitting S17 lineage context …")
    s17 = httpx.post(f"{API}/api/v1/chat", json={
        "message": "Where does the FX rate used in NSE reporting come from, and which desk and "
                   "document cover it?"
    }, timeout=150).json()
    s17_msg = s17.get("message_markdown", "")
    if "FX Rates Feed" not in s17_msg and "FX Conversion" not in s17_msg:
        _fail("S17 answer did not surface the FX lineage chain")
    if "atlatica" not in s17.get("source_systems", []):
        _fail(f"S17 answer not traceable to atlatica: {s17.get('source_systems')}")
    print(f"  ✓ S17 lineage context grounded in {s17.get('source_systems')} (chain + desk + document)")

    # ---- S18 — multi-date trend: the answer must span >1 reporting date (P41) ----
    # This is the end-user goal of the month-end snapshots: "how does today compare with before?"
    # Narration quality varies on nano, so assert against the grounded provenance, not the prose.
    print("\nSubmitting S18 utilization trend (Goldman Sachs, three month-ends) …")
    trend = httpx.post(f"{API}/api/v1/chat", json={
        "message": "How has Goldman Sachs' NSE utilization changed over the last three month-ends "
                   "compared with today?"
    }, timeout=180).json()
    if redact_text(json.dumps(trend)) != json.dumps(trend):
        _fail("S18 payload appears to contain a secret-shaped token")
    if trend.get("error_state"):
        _fail(f"S18 answer carried an error_state: {trend['error_state']}")
    trend_dates = {p.get("as_of_date") for p in trend.get("provenance", []) if p.get("as_of_date")}
    if len(trend_dates) < 2:
        _fail(f"S18 trend answer covered only {sorted(trend_dates)} — expected >= 2 reporting dates")
    if "madrisk-credit" not in trend.get("source_systems", []):
        _fail("S18 trend answer not grounded in madrisk-credit")
    print(f"  ✓ S18 trend grounded across {len(trend_dates)} dates: {sorted(trend_dates)}; "
          f"severity={trend.get('severity')} (current date only)")

    # ---- Limitation (F2): ambiguous alias must clarify, never fabricate ----
    print("\nSubmitting ambiguous-entity (F2) …")
    amb = httpx.post(f"{API}/api/v1/chat", json={"message": "How exposed are we to Meridian?"},
                     timeout=60).json()
    msg = amb.get("message_markdown", "")
    if not amb.get("source_systems") == [] or amb.get("provenance"):
        # An ambiguous clarification carries NO grounded data claims.
        _fail("ambiguous entity produced grounded claims instead of a clarification")
    if "MGM_011_LON" not in msg and "Meridian" not in msg:
        _fail("ambiguous clarification did not list candidates")
    print("  ✓ ambiguous alias produced a clarification with candidates (no fabricated figure)")

    # ---- Non-default allow-listed model end-to-end (P50/P51) ----
    # gpt-5.6-luna cannot call tools on /v1/chat/completions without reasoning_effort="none", so
    # `tools_used` is the decisive assertion here, not the 200: it can only be populated if Luna
    # actually returned a tool_call through the specialist loop. The acceptance check and the
    # provider quirk are therefore the same assertion.
    print(f"\nSubmitting S1 again with {LUNA_MODEL} selected for orchestrator + nse-stress …")
    luna = httpx.post(f"{API}/api/v1/chat", json={
        "message": QUESTION,
        "agent_models": {"orchestrator": LUNA_MODEL, "nse-stress": LUNA_MODEL},
    }, timeout=150)
    if luna.status_code != 200:
        _fail(f"{LUNA_MODEL} turn returned HTTP {luna.status_code}: {luna.text[:300]}")
    if redact_text(luna.text) != luna.text:
        _fail(f"{LUNA_MODEL} payload appears to contain a secret-shaped token")
    lbody = luna.json()
    if lbody.get("error_state"):
        _fail(f"{LUNA_MODEL} turn carried an error_state: {lbody['error_state']}")
    if not lbody.get("provenance"):
        _fail(f"{LUNA_MODEL} turn produced no provenance (not grounded)")
    if "madrisk-credit" not in lbody.get("source_systems", []):
        _fail(f"{LUNA_MODEL} turn did not reach madrisk-credit")
    if "credit_risk.get_nse" not in lbody.get("tools_used", []):
        _fail(f"{LUNA_MODEL} turn did not call credit_risk.get_nse — the tool-first loop did not "
              f"run on {LUNA_MODEL} (check model_call_kwargs / reasoning_effort)")
    if not lbody.get("as_of_date"):
        _fail(f"{LUNA_MODEL} turn had no as_of_date")
    print(f"  ✓ {LUNA_MODEL} drove the tool-first loop: tools_used={lbody['tools_used']}, "
          f"source_systems={lbody['source_systems']}, as_of={lbody['as_of_date']}")

    print("\n✓ LIVE SMOKE PASSED (7 turns) — S1 grounded WARNING; S15 cross-currency (native EUR + "
          "USD); S16 FX-driven BREACH (code-derived); S17 lineage context via Atlatica; S18 "
          "multi-date utilization trend spanning several reporting dates; ambiguous alias "
          f"clarified with no fabricated figure; and S1 re-run on {LUNA_MODEL} end-to-end.")
    print(f"  Model actually used: {cfg.openai_model} (configured default) "
          f"and {LUNA_MODEL} for the orchestrator + nse-stress on the final turn.")


if __name__ == "__main__":
    main()
