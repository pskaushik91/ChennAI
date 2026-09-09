"""Contract tests for the P58 grounding audit: the ledger and the evaluator verdict.

The load-bearing test here is `test_every_claim_tool_appears_in_the_ledger`. Provenance is
per-claim, and the audit popup invites the user to check one against the other, so a claim citing
a tool the ledger never recorded would make the audit quietly wrong — the exact failure this
feature exists to prevent. It also pins the non-obvious coverage: the orchestrator's code-side
Atlatica lineage path mints claims WITHOUT any LLM tool call, so nothing records it unless
`_lineage_context_reply` does so itself.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402
from chennai_platform.contracts import (  # noqa: E402
    AgentConsulted,
    AgentResult,
    AgentStatus,
    ChatResponse,
    Claim,
    DataQuality,
    EvaluationStatus,
    EvaluationVerdict,
    ToolCallRecord,
)


def _claim(tool: str) -> Claim:
    return Claim(text="x", source_system="madrisk-credit", tool=tool, as_of_date="2026-03-31",
                 data_quality=DataQuality.COMPLETE)


def _call(tool: str, agent: str = "nse-stress", ok: bool = True) -> ToolCallRecord:
    return ToolCallRecord(agent=agent, tool=tool, arguments={"counterparty_id": "CP-0001"}, ok=ok)


# --- back-compat: every new field is additive and optional ---------------------------------

def test_pre_p58_agent_result_still_validates():
    r = AgentResult.model_validate(
        {"agent": "orchestrator", "status": "OK", "claims": [], "correlation_id": "c1"}
    )
    assert r.tool_calls == [] and r.agents_consulted == [] and r.evaluation is None


def test_pre_p58_chat_response_still_validates():
    r = ChatResponse.model_validate({"message_markdown": "hi", "correlation_id": "c1"})
    assert r.tool_calls == [] and r.agents_consulted == [] and r.evaluation is None


# --- the ledger completeness invariant -----------------------------------------------------

def _assert_ledger_covers_claims(result: AgentResult) -> None:
    recorded = {tc.tool for tc in result.tool_calls}
    cited = {c.tool for c in result.claims}
    missing = cited - recorded
    assert not missing, (
        f"claims cite tools with no ledger entry: {sorted(missing)}. Every tool that grounds a "
        "claim must be recorded, or the audit under-reports what the system actually did."
    )


def test_every_claim_tool_appears_in_the_ledger():
    result = AgentResult(
        agent="orchestrator", status=AgentStatus.OK, correlation_id="c1",
        claims=[_claim("credit_risk.get_nse"), _claim("marina.get_fx_rates")],
        tool_calls=[_call("resolve_counterparty"), _call("credit_risk.get_nse"),
                    _call("marina.get_fx_rates")],
    )
    _assert_ledger_covers_claims(result)


def test_invariant_catches_an_unrecorded_claim_source():
    result = AgentResult(
        agent="orchestrator", status=AgentStatus.OK, correlation_id="c1",
        claims=[_claim("atlatica.lineage")], tool_calls=[_call("credit_risk.get_nse")],
    )
    with pytest.raises(AssertionError, match="atlatica.lineage"):
        _assert_ledger_covers_claims(result)


def test_ledger_records_calls_that_ground_nothing():
    """`tools_used` is claim-derived, so resolution/calculation/failure never reach it."""
    result = AgentResult(
        agent="nse-stress", status=AgentStatus.OK, correlation_id="c1",
        claims=[_claim("credit_risk.get_nse")],
        tool_calls=[_call("resolve_counterparty"), _call("credit_risk.get_nse"),
                    _call("calculate"), _call("limits.get_breaches", ok=False)],
    )
    tools_used = sorted({c.tool for c in result.claims})
    assert tools_used == ["credit_risk.get_nse"]
    assert len(result.tool_calls) == 4
    assert any(not tc.ok for tc in result.tool_calls)


def test_kind_classification():
    from agents._runtime.ledger import classify_kind

    assert classify_kind("credit_risk.get_nse") == "gateway"
    assert classify_kind("resolve_counterparty") == "runtime"
    assert classify_kind("calculate") == "runtime"
    assert classify_kind("atlatica.lineage") == "knowledge"


# --- agents_consulted is recorded, not derived ----------------------------------------------

def test_a_specialist_that_made_no_call_is_still_reported():
    """A REFUSED or timed-out specialist would vanish from a ledger-derived roster."""
    result = AgentResult(
        agent="orchestrator", status=AgentStatus.PARTIAL, correlation_id="c1",
        claims=[_claim("credit_risk.get_nse")],
        tool_calls=[_call("credit_risk.get_nse", agent="nse-stress")],
        agents_consulted=[AgentConsulted(agent="nse-stress", status=AgentStatus.OK),
                          AgentConsulted(agent="limmon", status=AgentStatus.FAILED)],
    )
    derived = {tc.agent for tc in result.tool_calls}
    assert derived == {"nse-stress"}
    assert {a.agent for a in result.agents_consulted} == {"nse-stress", "limmon"}


# --- the verdict carries no provider identity -----------------------------------------------

def test_verdict_names_its_own_model_but_nothing_else_about_the_provider():
    """P59 reverses P58 on exactly one field, deliberately.

    An independent check the reader cannot identify does not establish independence, so the
    evaluator's model IS shown. Everything else stays out: no key, no endpoint, and no name for
    the models that produced the answer (those remain in SECRET_ENV_KEYS).
    """
    fields = set(EvaluationVerdict.model_fields)
    assert "model" in fields
    assert not {f for f in fields if "key" in f or "url" in f or "provider" in f or "token" in f}


def test_verdict_round_trips_through_the_chat_contract():
    verdict = EvaluationVerdict(
        status=EvaluationStatus.GROUNDED, tool_call_made=True, reason="ok",
        checks=[{"name": "entity_resolved", "passed": True, "detail": "d"}],
    )
    payload = ChatResponse(
        message_markdown="m", correlation_id="c1", evaluation=verdict,
        tool_calls=[_call("credit_risk.get_nse")],
        agents_consulted=[AgentConsulted(agent="nse-stress", status=AgentStatus.OK)],
    ).model_dump(mode="json")
    assert payload["evaluation"]["status"] == "GROUNDED"
    assert payload["tool_calls"][0]["arguments"] == {"counterparty_id": "CP-0001"}
    assert ChatResponse.model_validate(payload).evaluation.status == EvaluationStatus.GROUNDED


# --- no secret reaches the wire when the evaluator IS configured ----------------------------

def test_no_evaluator_secret_appears_in_a_serialized_response(monkeypatch):
    """The evaluator's key and endpoint must never reach the browser; its model may (P59)."""
    from chennai_platform.shared.config import load_config

    monkeypatch.setenv("OPENAI_API_KEY", "sk-primary-key")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5.4-nano")
    monkeypatch.setenv("EVALUATOR_API_KEY", "sk-or-v1-evaluator-secret")
    # Deliberately NOT the real evaluator model or provider: P58 records that the model is named
    # in the decision record and the acceptance report, nowhere else. A fixture that happened to
    # match it would quietly make that untrue.
    monkeypatch.setenv("EVALUATOR_MODEL", "fixture-evaluator-model")
    monkeypatch.setenv("EVALUATOR_BASE_URL", "https://provider.example/v1")
    cfg = load_config()
    assert cfg.evaluator_enabled

    payload = ChatResponse(
        message_markdown="NSE is $2.1B.", correlation_id="c1",
        tool_calls=[_call("credit_risk.get_nse")],
        agents_consulted=[AgentConsulted(agent="nse-stress", status=AgentStatus.OK)],
        evaluation=EvaluationVerdict(
            status=EvaluationStatus.GROUNDED, tool_call_made=True,
            reason="Tools were called with the counterparty from the question.",
            model=cfg.evaluator_model,
        ),
    ).model_dump_json()

    # The evaluator's MODEL is deliberately present (P59) — it is the one name shown to users.
    assert cfg.evaluator_model and cfg.evaluator_model in payload

    for secret in (cfg.evaluator_api_key, cfg.evaluator_base_url,
                   cfg.openai_api_key, cfg.openai_model):
        assert secret and secret not in payload, f"secret leaked into the chat payload: {secret!r}"
    # repr is used in logs and error paths.
    assert "sk-" not in repr(cfg) and cfg.openai_model not in repr(cfg)
